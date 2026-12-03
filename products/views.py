from django.shortcuts import render, redirect, get_object_or_404
from .models import Product, Issue, Return, Expense
from .forms import ProductForm, IssueForm, ReturnForm
from django.utils.timezone import now
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count
from datetime import datetime
import csv
from django.http import HttpResponse
from django.contrib.auth.models import Group
from django.contrib import messages
from .permissions import admin_required, operator_or_admin_required
from .forms import CreateInventoryUserForm, ExpenseForm
from decimal import Decimal
from datetime import date



@login_required
@admin_required
def dashboard(request):
    today = now().date()
    products = Product.objects.all()

    total_products = products.count()
    total_stock = products.aggregate(total=Sum("quantity"))["total"] or 0
    total_stock_value = sum(
        (product.cost_price * product.quantity for product in products),
        Decimal("0.00"),
    )
    total_issued_products = Issue.objects.aggregate(
        total=Sum("issued_quantity")
    )["total"] or 0

    low_stock_products = products.filter(quantity__gt=0, quantity__lte=5)
    out_of_stock_products = products.filter(quantity=0)

    top_issued_products = (
        Issue.objects.values("product__name")
        .annotate(total_quantity=Sum("issued_quantity"), issue_count=Count("id"))
        .order_by("-total_quantity", "product__name")[:5]
    )

    # Build a rolling six-month view, including the current month.
    monthly_performance = []
    for offset in range(5, -1, -1):
        month_index = today.month - 1 - offset
        year = today.year + month_index // 12
        month = month_index % 12 + 1
        month_start = date(year, month, 1)
        next_month_index = month + 1
        next_month_year = year
        if next_month_index == 13:
            next_month_index = 1
            next_month_year += 1
        next_month_start = date(next_month_year, next_month_index, 1)

        month_issues = Issue.objects.filter(
            issued_date__date__gte=month_start,
            issued_date__date__lt=next_month_start,
        )
        month_returns = Return.objects.filter(
            return_date__date__gte=month_start,
            return_date__date__lt=next_month_start,
        )
        month_expenses = Expense.objects.filter(
            expense_date__gte=month_start,
            expense_date__lt=next_month_start,
        )
        issued_revenue = sum(
            ((item.unit_price_at_issue or item.product.unit_price) * item.issued_quantity
             for item in month_issues.select_related("product")),
            Decimal("0.00"),
        )
        returned_revenue = sum(
            ((item.unit_price_at_return or item.product.unit_price) * item.return_quantity
             for item in month_returns.select_related("product")),
            Decimal("0.00"),
        )
        expenses_total = month_expenses.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        monthly_performance.append({
            "label": month_start.strftime("%b %Y"),
            "revenue": issued_revenue - returned_revenue,
            "expenses": expenses_total,
        })

    max_monthly_amount = max(
        (max(item["revenue"], item["expenses"]) for item in monthly_performance),
        default=Decimal("0.00"),
    )
    max_monthly_amount = max(max_monthly_amount, Decimal("1.00"))

    recent_issues = Issue.objects.select_related("product").order_by("-issued_date")[:5]
    recent_returns = Return.objects.select_related("product").order_by("-return_date")[:5]

    context = {
        "today": today,
        "current_month": monthly_performance[-1],
        "total_products": total_products,
        "total_stock": total_stock,
        "total_stock_value": total_stock_value,
        "total_issued_products": total_issued_products,
        "low_stock_count": low_stock_products.count(),
        "out_of_stock_count": out_of_stock_products.count(),
        "low_stock_products": low_stock_products.order_by("quantity", "name")[:5],
        "out_of_stock_products": out_of_stock_products.order_by("name")[:5],
        "top_issued_products": top_issued_products,
        "monthly_performance": monthly_performance,
        "max_monthly_amount": max_monthly_amount,
        "recent_issues": recent_issues,
        "recent_returns": recent_returns,
    }
    return render(request, "products/dashboard.html", context)



# products views here 
@login_required
@operator_or_admin_required
def product_list(request):
    products = Product.objects.all()
    return render(request, 'products/product_list.html', {'products': products})


@login_required
@operator_or_admin_required
def product_detail(request, id):
    product = get_object_or_404(Product, id=id)
    recent_issues = product.issue_set.order_by("-issued_date")[:10]
    recent_returns = product.return_set.order_by("-return_date")[:10]
    return render(request, "products/product_detail.html", {
        "product": product,
        "recent_issues": recent_issues,
        "recent_returns": recent_returns,
    })



@login_required
@admin_required
def product_create(request):
    form = ProductForm(request.POST or None)
    if form.is_valid():
        form.save()
        return redirect('product_list')
    return render(request, 'products/product_form.html', {'form': form})

@login_required
@admin_required
def product_update(request, id):
    product = get_object_or_404(Product, id=id)
    form = ProductForm(request.POST or None, instance=product)
    if form.is_valid():
        form.save()
        return redirect('product_detail', id=product.id)
    return render(request, 'products/product_form.html', {'form': form, 'product': product})

@login_required
@admin_required
def product_delete(request, id):
    product = get_object_or_404(Product, id=id)
    if request.method == 'POST':
        product.delete()
        return redirect('product_list')
    return render(request, 'products/product_confirm_delete.html', {'product': product})



#issue  product
@login_required
@operator_or_admin_required
def issue_product(request, id):
    product = get_object_or_404(Product, id=id)
    form = IssueForm(request.POST or None)
    error = None

    if form.is_valid():
        issue_qty = form.cleaned_data['issued_quantity']

        if issue_qty > product.quantity:
            error = "Issued quantity cannot be greater than available stock."
        else:
            product.quantity -= issue_qty
            product.save()   # updates total_price automatically

            issue = form.save(commit=False)
            issue.product = product
            issue.unit_price_at_issue = product.unit_price
            issue.unit_cost_at_issue = product.cost_price
            issue.save()

            return redirect('product_detail', id=product.id)

    return render(request, 'products/issue_product.html', {
        'product': product,
        'form': form,
        'error': error
    })

@login_required
@admin_required
def issue_history(request):
    issues = Issue.objects.select_related('product').order_by('-issued_date')
    start_value = request.GET.get('start_date', '').strip()
    end_value = request.GET.get('end_date', '').strip()

    try:
        if start_value:
            start_date = date.fromisoformat(start_value)
            issues = issues.filter(issued_date__date__gte=start_date)
        if end_value:
            end_date = date.fromisoformat(end_value)
            issues = issues.filter(issued_date__date__lte=end_date)
        if start_value and end_value and start_date > end_date:
            messages.error(request, "The start date cannot be later than the end date.")
            issues = Issue.objects.none()
    except ValueError:
        messages.error(request, "Invalid date filter. Please select valid dates.")
        issues = Issue.objects.none()

    return render(request, 'products/issue_history.html', {
        'issues': issues,
        'start_date': start_value,
        'end_date': end_value,
    })



# Return Product 
@login_required
@admin_required
def return_product(request, id):
    product = get_object_or_404(Product, id=id)
    form = ReturnForm(request.POST or None)

    if form.is_valid():
        return_qty = form.cleaned_data['return_quantity']
        product.quantity += return_qty
        product.save()

        ret = form.save(commit=False)
        ret.product = product
        ret.unit_price_at_return = product.unit_price
        ret.unit_cost_at_return = product.cost_price
        ret.save()

        return redirect('product_detail', id=product.id)

    return render(request, 'products/return_product.html', {
        'product': product,
        'form': form
    })

@login_required
@admin_required
def daily_issue_report(request):
    today = now().date()
    issues = Issue.objects.filter(issued_date__date=today)

    total_issued = sum(i.issued_quantity for i in issues)

    return render(request, 'products/daily_issue_report.html', {
        'issues': issues,
        'total_issued': total_issued,
        'today': today
    })

# stock alert 
@login_required
@operator_or_admin_required
def stock_alerts(request):
    low_stock_products = Product.objects.filter(quantity__lte=5)
    return render(request, 'products/stock_alerts.html', {
        'products': low_stock_products
    })







# =========================
# Daily Sales Report
# =========================
@login_required
@admin_required
def daily_sales_report(request):
    today = now().date()
    issues_today = Issue.objects.select_related('product').filter(issued_date__date=today)

    # Pre-calculate totals for template
    issue_data = []
    total_qty = 0
    total_sales = 0

    for i in issues_today:
        total = i.issued_quantity * i.product.unit_price
        total_qty += i.issued_quantity
        total_sales += total
        issue_data.append({
            'product': i.product,
            'quantity': i.issued_quantity,
            'unit_price': i.product.unit_price,
            'total': total,
            'time': i.issued_date.time(),
        })

    context = {
        'issue_data': issue_data,
        'total_qty': total_qty,
        'total_sales': total_sales,
        'date': today,
    }
    return render(request, 'products/daily_sales_report.html', context)


# =========================
# Monthly Sales Report
# =========================
@login_required
@admin_required
def monthly_sales_report(request):
    # Get selected month from URL (?month=YYYY-MM)
    selected_month = request.GET.get('month')

    if selected_month:
        try:
            year, month = map(int, selected_month.split('-'))

            issues = Issue.objects.filter(
                issued_date__year=year,
                issued_date__month=month
            )

            display_month = datetime(year, month, 1).strftime("%B %Y")

        except ValueError:
            # If invalid month format, fallback to current month
            today = now()
            issues = Issue.objects.filter(
                issued_date__year=today.year,
                issued_date__month=today.month
            )
            display_month = today.strftime("%B %Y")
            selected_month = f"{today.year}-{today.month:02d}"

    else:
        # Default: current month
        today = now()
        issues = Issue.objects.filter(
            issued_date__year=today.year,
            issued_date__month=today.month
        )

        display_month = today.strftime("%B %Y")
        selected_month = f"{today.year}-{today.month:02d}"

    issue_data = []
    total_sales = 0
    total_qty = 0

    for i in issues.select_related('product'):
        total = i.issued_quantity * i.product.unit_price

        issue_data.append({
            'product': i.product,
            'quantity': i.issued_quantity,
            'unit_price': i.product.unit_price,
            'total': total,
            'date': i.issued_date.date(),
            'time': i.issued_date.time(),
        })

        total_sales += total
        total_qty += i.issued_quantity

    context = {
        'issue_data': issue_data,
        'total_sales': total_sales,
        'total_qty': total_qty,
        'month': display_month,
        'selected_month': selected_month,
    }

    return render(request, 'products/monthly_sales_report.html', context)

@admin_required
def export_daily_sales_csv(request):
    today = now().date()

    issues = Issue.objects.filter(
        issued_date__date=today
    ).select_related('product')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="daily_sales.csv"'

    writer = csv.writer(response)

    writer.writerow([
        'SL', 'Product', 'Quantity', 'Unit Price', 'Total', 'Time'
    ])

    total_sales = 0

    for idx, i in enumerate(issues, 1):
        total = i.issued_quantity * i.product.unit_price
        total_sales += total

        writer.writerow([
            idx,
            i.product.name,
            i.issued_quantity,
            i.product.unit_price,
            total,
            i.issued_date.strftime("%H:%M")
        ])

    writer.writerow([])
    writer.writerow(['', '', '', 'Total Sales:', total_sales])

    return response

@admin_required
def export_monthly_sales_csv(request):
    import csv
    from django.utils.timezone import now

    selected_month = request.GET.get('month')

    if selected_month:
        year, month = map(int, selected_month.split('-'))
    else:
        today = now()
        year, month = today.year, today.month

    issues = Issue.objects.filter(
        issued_date__year=year,
        issued_date__month=month
    ).select_related('product')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="monthly_sales.csv"'

    writer = csv.writer(response)

    writer.writerow([
        'SL','Product','Quantity','Unit Price','Total','Date','Time'
    ])

    total_sales = 0

    for idx, i in enumerate(issues, 1):
        total = i.issued_quantity * i.product.unit_price
        total_sales += total

        writer.writerow([
            idx,
            i.product.name,
            i.issued_quantity,
            i.product.unit_price,
            total,
            i.issued_date.strftime("%Y-%m-%d"),
            i.issued_date.strftime("%H:%M")
        ])

    writer.writerow([])
    writer.writerow(['', '', '', '', 'Total Sales:', total_sales])

    return response


@admin_required
def create_inventory_user(request):
    if request.method == "POST":
        form = CreateInventoryUserForm(request.POST)
        if form.is_valid():
            user = form.save()
            operator_group, _ = Group.objects.get_or_create(name="Inventory Operators")
            user.groups.add(operator_group)
            messages.success(request, f"Account for {user.username} was created successfully.")
            return redirect("create_inventory_user")
    else:
        form = CreateInventoryUserForm()
    return render(request, "products/create_inventory_user.html", {"form": form})


@login_required
@admin_required
def expense_list_create(request):
    if request.method == "POST":
        form = ExpenseForm(request.POST)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.created_by = request.user
            expense.save()
            messages.success(request, "Expense recorded successfully.")
            return redirect("expense_list")
    else:
        form = ExpenseForm()
    expenses = Expense.objects.all()[:100]
    total_expenses = sum((item.amount for item in expenses), Decimal("0.00"))
    return render(request, "products/expense_list.html", {
        "form": form, "expenses": expenses, "total_expenses": total_expenses,
    })


@login_required
@admin_required
def profit_loss_report(request):
    today = now().date()
    first_day = today.replace(day=1)
    start_value = request.GET.get("start_date", first_day.isoformat())
    end_value = request.GET.get("end_date", today.isoformat())
    try:
        start_date = date.fromisoformat(start_value)
        end_date = date.fromisoformat(end_value)
        if start_date > end_date:
            raise ValueError
    except (TypeError, ValueError):
        start_date, end_date = first_day, today
        messages.error(request, "Invalid date range. Showing the current month.")

    issues = Issue.objects.filter(issued_date__date__gte=start_date, issued_date__date__lte=end_date).select_related("product")
    returns = Return.objects.filter(return_date__date__gte=start_date, return_date__date__lte=end_date).select_related("product")
    expenses = Expense.objects.filter(expense_date__gte=start_date, expense_date__lte=end_date)

    sales_revenue = Decimal("0.00")
    cost_of_goods_sold = Decimal("0.00")
    for issue in issues:
        sale_price = issue.unit_price_at_issue or issue.product.unit_price
        sales_revenue += sale_price * issue.issued_quantity
        cost_of_goods_sold += issue.unit_cost_at_issue * issue.issued_quantity

    returned_revenue = Decimal("0.00")
    returned_cost = Decimal("0.00")
    for returned in returns:
        sale_price = returned.unit_price_at_return or returned.product.unit_price
        returned_revenue += sale_price * returned.return_quantity
        returned_cost += returned.unit_cost_at_return * returned.return_quantity

    revenue = sales_revenue - returned_revenue
    net_cogs = cost_of_goods_sold - returned_cost
    gross_profit = revenue - net_cogs
    total_expenses = sum((expense.amount for expense in expenses), Decimal("0.00"))
    net_profit = gross_profit - total_expenses
    expense_breakdown = []
    for category, label in Expense.Category.choices:
        amount = sum((item.amount for item in expenses if item.category == category), Decimal("0.00"))
        if amount:
            expense_breakdown.append({"category": label, "amount": amount})

    return render(request, "products/profit_loss_report.html", {
        "start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "sales_revenue": sales_revenue, "returned_revenue": returned_revenue,
        "revenue": revenue, "cost_of_goods_sold": net_cogs,
        "gross_profit": gross_profit, "expense_breakdown": expense_breakdown,
        "total_expenses": total_expenses, "net_profit": net_profit,
        "is_profit": net_profit >= 0, "issue_count": issues.count(),
        "expense_count": expenses.count(),
    })


@login_required
@admin_required
def export_profit_loss_csv(request):
    today = now().date()
    start_value = request.GET.get("start_date", today.replace(day=1).isoformat())
    end_value = request.GET.get("end_date", today.isoformat())
    try:
        start_date = date.fromisoformat(start_value)
        end_date = date.fromisoformat(end_value)
        if start_date > end_date:
            raise ValueError
    except (TypeError, ValueError):
        start_date, end_date = today.replace(day=1), today

    issues = Issue.objects.filter(issued_date__date__range=(start_date, end_date)).select_related("product")
    returns = Return.objects.filter(return_date__date__range=(start_date, end_date)).select_related("product")
    expenses = Expense.objects.filter(expense_date__range=(start_date, end_date))
    sales = sum(((item.unit_price_at_issue or item.product.unit_price) * item.issued_quantity for item in issues), Decimal("0.00"))
    cogs = sum((item.unit_cost_at_issue * item.issued_quantity for item in issues), Decimal("0.00"))
    returned_sales = sum(((item.unit_price_at_return or item.product.unit_price) * item.return_quantity for item in returns), Decimal("0.00"))
    returned_cogs = sum((item.unit_cost_at_return * item.return_quantity for item in returns), Decimal("0.00"))
    revenue = sales - returned_sales
    net_cogs = cogs - returned_cogs
    gross_profit = revenue - net_cogs
    total_expenses = sum((item.amount for item in expenses), Decimal("0.00"))
    net_profit = gross_profit - total_expenses

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="profit_loss_report.csv"'
    writer = csv.writer(response)
    writer.writerow(["Profit & Loss Report", start_date.isoformat(), end_date.isoformat()])
    writer.writerow(["Sales revenue", sales])
    writer.writerow(["Sales returns", returned_sales])
    writer.writerow(["Net revenue", revenue])
    writer.writerow(["Cost of goods sold", net_cogs])
    writer.writerow(["Gross profit", gross_profit])
    writer.writerow(["Operating expenses", total_expenses])
    writer.writerow(["Net profit / (loss)", net_profit])
    writer.writerow([])
    writer.writerow(["Expense category", "Description", "Date", "Amount"])
    for expense in expenses:
        writer.writerow([expense.category, expense.description, expense.expense_date, expense.amount])
    return response
