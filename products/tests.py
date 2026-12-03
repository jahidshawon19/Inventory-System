from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Expense, Issue, Product, Return


class InventoryPageTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="inventory-test-user",
            password="test-password-123",
            is_staff=True,
        )
        self.product = Product.objects.create(
            name="Test keyboard",
            unit_price=Decimal("1250.00"),
            quantity=20,
        )
        self.client.force_login(self.user)

    def test_login_page_is_available(self):
        self.client.logout()
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_product_list_displays_inventory(self):
        response = self.client.get(reverse("product_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test keyboard")
        self.assertContains(response, "View")

    def test_product_details_page_displays_product_and_transaction_history(self):
        Issue.objects.create(product=self.product, issued_quantity=2)
        Return.objects.create(product=self.product, return_quantity=1)
        response = self.client.get(reverse("product_detail", args=[self.product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test keyboard")
        self.assertContains(response, "Recent issue history")
        self.assertContains(response, "Recent return history")
        self.assertContains(response, "Edit")
        self.assertContains(response, "Delete")

    def test_product_create_page_loads(self):
        response = self.client.get(reverse("product_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Save product")

    def test_product_can_be_created(self):
        response = self.client.post(reverse("product_create"), {
            "name": "New test mouse",
            "unit_price": "850.00",
            "cost_price": "600.00",
            "quantity": "15",
        })
        self.assertRedirects(response, reverse("product_list"))
        product = Product.objects.get(name="New test mouse")
        self.assertEqual(product.unit_price, Decimal("850.00"))
        self.assertEqual(product.cost_price, Decimal("600.00"))
        self.assertEqual(product.quantity, 15)
        self.assertEqual(product.total_price, Decimal("12750.00"))

    def test_inventory_pages_load(self):
        page_names = [
            "product_create",
            "issue_history",
            "stock_alerts",
            "daily_issue_report",
            "daily_sales_report",
            "monthly_sales_report",
        ]
        for page_name in page_names:
            with self.subTest(page=page_name):
                response = self.client.get(reverse(page_name))
                self.assertEqual(response.status_code, 200)

    def test_issue_product_reduces_stock(self):
        response = self.client.post(
            reverse("issue_product", args=[self.product.pk]),
            {"issued_quantity": 3},
        )
        self.assertRedirects(response, reverse("product_detail", args=[self.product.pk]))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 17)
        self.assertEqual(Issue.objects.filter(product=self.product).count(), 1)

    def test_return_product_increases_stock(self):
        response = self.client.post(
            reverse("return_product", args=[self.product.pk]),
            {"return_quantity": 2},
        )
        self.assertRedirects(response, reverse("product_detail", args=[self.product.pk]))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 22)
        self.assertEqual(Return.objects.filter(product=self.product).count(), 1)

    def test_product_list_requires_authentication(self):
        self.client.logout()
        response = self.client.get(reverse("product_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class InventoryRolePermissionTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_superuser(
            username="role-admin", email="admin@example.com", password="admin-password-123"
        )
        self.operator = user_model.objects.create_user(
            username="stock-operator", password="operator-password-123"
        )
        from django.contrib.auth.models import Group
        group, _ = Group.objects.get_or_create(name="Inventory Operators")
        self.operator.groups.add(group)
        self.product = Product.objects.create(
            name="Role test product", unit_price=Decimal("50.00"), quantity=10
        )

    def test_operator_can_issue_product_and_view_stock_alerts(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(reverse("product_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("stock_alerts")).status_code, 200)
        response = self.client.post(
            reverse("issue_product", args=[self.product.pk]), {"issued_quantity": 2}
        )
        self.assertRedirects(response, reverse("product_detail", args=[self.product.pk]))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    def test_operator_can_view_product_details_but_admin_actions_remain_restricted(self):
        self.client.force_login(self.operator)
        response = self.client.get(reverse("product_detail", args=[self.product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Issue")
        self.assertNotContains(response, "Edit")
        self.assertNotContains(response, "Delete")
        self.assertNotContains(response, "Return")

    def test_operator_cannot_access_admin_features(self):
        self.client.force_login(self.operator)
        restricted_pages = [
            reverse("product_create"), reverse("product_update", args=[self.product.pk]),
            reverse("product_delete", args=[self.product.pk]), reverse("return_product", args=[self.product.pk]), reverse("issue_history"),
            reverse("daily_issue_report"), reverse("daily_sales_report"),
            reverse("monthly_sales_report"), reverse("create_inventory_user"),
        ]
        for url in restricted_pages:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_can_create_restricted_operator_account(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("create_inventory_user"), {
            "username": "new-operator", "email": "operator@example.com",
            "password1": "Safe-test-password-123!",
            "password2": "Safe-test-password-123!",
        })
        self.assertRedirects(response, reverse("create_inventory_user"))
        created = get_user_model().objects.get(username="new-operator")
        self.assertFalse(created.is_staff)
        self.assertFalse(created.is_superuser)
        self.assertTrue(created.groups.filter(name="Inventory Operators").exists())

    def test_operator_cannot_export_reports(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(reverse("export_daily_sales_csv")).status_code, 403)
        self.assertEqual(self.client.get(reverse("export_monthly_sales_csv")).status_code, 403)


class MobileResponsiveLayoutTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="mobile-admin", email="mobile@example.com", password="mobile-password-123"
        )
        self.client.force_login(self.admin)

    def test_shared_layout_has_mobile_navigation_and_responsive_table_support(self):
        response = self.client.get(reverse("product_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="viewport"')
        self.assertContains(response, 'id="mobileNavigation"')
        self.assertContains(response, "toggleMobileNavigation")
        self.assertContains(response, "mobile-table")
        self.assertContains(response, "data-label")

    def test_mobile_navigation_contains_all_admin_destinations(self):
        response = self.client.get(reverse("product_list"))
        for destination in [
            "Products", "Stock alerts", "Add product", "Issue history",
            "Create user", "Daily issue report", "Daily sales", "Monthly sales",
        ]:
            with self.subTest(destination=destination):
                self.assertContains(response, destination)


class ProfitLossFeatureTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="finance-admin", email="finance@example.com", password="finance-password-123"
        )
        self.operator = get_user_model().objects.create_user(
            username="finance-operator", password="finance-operator-password"
        )
        from django.contrib.auth.models import Group
        group, _ = Group.objects.get_or_create(name="Inventory Operators")
        self.operator.groups.add(group)
        self.product = Product.objects.create(
            name="Finance test item", unit_price=Decimal("100.00"),
            cost_price=Decimal("60.00"), quantity=10,
        )

    def test_issue_stores_historical_sale_and_cost_prices(self):
        self.client.force_login(self.operator)
        response = self.client.post(reverse("issue_product", args=[self.product.pk]), {"issued_quantity": 2})
        self.assertRedirects(response, reverse("product_detail", args=[self.product.pk]))
        issue = Issue.objects.get(product=self.product)
        self.assertEqual(issue.unit_price_at_issue, Decimal("100.00"))
        self.assertEqual(issue.unit_cost_at_issue, Decimal("60.00"))

    def test_profit_loss_calculates_revenue_cogs_expenses_and_net_profit(self):
        from django.utils import timezone
        Issue.objects.create(
            product=self.product, issued_quantity=2,
            unit_price_at_issue=Decimal("100.00"), unit_cost_at_issue=Decimal("60.00"),
        )
        Expense.objects.create(
            category=Expense.Category.RENT, description="Office rent",
            amount=Decimal("30.00"), expense_date=timezone.localdate(),
        )
        self.client.force_login(self.admin)
        response = self.client.get(reverse("profit_loss_report"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["revenue"], Decimal("200.00"))
        self.assertEqual(response.context["cost_of_goods_sold"], Decimal("120.00"))
        self.assertEqual(response.context["gross_profit"], Decimal("80.00"))
        self.assertEqual(response.context["total_expenses"], Decimal("30.00"))
        self.assertEqual(response.context["net_profit"], Decimal("50.00"))

    def test_expense_can_be_recorded_by_admin(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("expense_list"), {
            "category": "Utilities", "description": "Electricity bill",
            "amount": "45.50", "expense_date": "2026-12-01",
        })
        self.assertRedirects(response, reverse("expense_list"))
        self.assertEqual(Expense.objects.count(), 1)

    def test_operator_cannot_access_financial_pages_or_exports(self):
        self.client.force_login(self.operator)
        for url in [reverse("profit_loss_report"), reverse("expense_list"), reverse("export_profit_loss_csv")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_profit_loss_date_filter_excludes_other_periods(self):
        from datetime import date
        Expense.objects.create(
            category="Other", description="Old expense", amount=Decimal("999.00"),
            expense_date=date(2020, 1, 1),
        )
        self.client.force_login(self.admin)
        response = self.client.get(reverse("profit_loss_report"), {
            "start_date": "2026-12-01", "end_date": "2026-12-01",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_expenses"], Decimal("0.00"))

class IssueHistoryDateFilterTests(TestCase):
    def setUp(self):
        from datetime import date, datetime, time
        from django.utils import timezone

        self.admin = get_user_model().objects.create_superuser(
            username="issue-filter-admin", email="issue-filter@example.com",
            password="issue-filter-password-123",
        )
        self.product = Product.objects.create(
            name="Date filter product", unit_price=Decimal("75.00"), quantity=20,
        )
        first = timezone.make_aware(datetime.combine(date(2026, 11, 10), time(9, 0)))
        second = timezone.make_aware(datetime.combine(date(2026, 11, 20), time(9, 0)))
        third = timezone.make_aware(datetime.combine(date(2026, 12, 2), time(9, 0)))
        first_issue = Issue.objects.create(product=self.product, issued_quantity=1)
        second_issue = Issue.objects.create(product=self.product, issued_quantity=2)
        third_issue = Issue.objects.create(product=self.product, issued_quantity=3)
        Issue.objects.filter(pk=first_issue.pk).update(issued_date=first)
        Issue.objects.filter(pk=second_issue.pk).update(issued_date=second)
        Issue.objects.filter(pk=third_issue.pk).update(issued_date=third)
        self.client.force_login(self.admin)

    def test_issue_history_filters_inclusive_date_range(self):
        response = self.client.get(reverse("issue_history"), {
            "start_date": "2026-11-10", "end_date": "2026-11-20",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["issues"].values_list("issued_quantity", flat=True)), [2, 1])

    def test_issue_history_supports_single_date_bound(self):
        response = self.client.get(reverse("issue_history"), {"start_date": "2026-11-20"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["issues"].values_list("issued_quantity", flat=True)), [3, 2])

    def test_issue_history_invalid_range_returns_no_records(self):
        response = self.client.get(reverse("issue_history"), {
            "start_date": "2026-12-20", "end_date": "2026-12-01",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["issues"].count(), 0)



class AdvancedDashboardTests(TestCase):
    def setUp(self):
        from datetime import date
        from django.utils import timezone
        self.admin = get_user_model().objects.create_superuser(
            username="dashboard-admin", email="dashboard@example.com",
            password="dashboard-password-123",
        )
        self.product = Product.objects.create(
            name="Dashboard monitor", unit_price=Decimal("250.00"),
            cost_price=Decimal("150.00"), quantity=4,
        )
        self.client.force_login(self.admin)

    def test_dashboard_shows_stock_valuation_issue_totals_and_stock_alert_counts(self):
        Issue.objects.create(
            product=self.product, issued_quantity=3,
            unit_price_at_issue=Decimal("250.00"), unit_cost_at_issue=Decimal("150.00"),
        )
        Product.objects.create(
            name="Out of stock item", unit_price=Decimal("100.00"),
            cost_price=Decimal("60.00"), quantity=0,
        )
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_stock_value"], Decimal("600.00"))
        self.assertEqual(response.context["total_issued_products"], 3)
        self.assertEqual(response.context["low_stock_count"], 1)
        self.assertEqual(response.context["out_of_stock_count"], 1)
        self.assertContains(response, "Most frequently issued products")

    def test_dashboard_monthly_revenue_uses_issue_price_snapshot_and_expenses(self):
        from django.utils import timezone
        today = timezone.localdate()
        Issue.objects.create(
            product=self.product, issued_quantity=2,
            unit_price_at_issue=Decimal("200.00"), unit_cost_at_issue=Decimal("100.00"),
        )
        Return.objects.create(
            product=self.product, return_quantity=1,
            unit_price_at_return=Decimal("200.00"), unit_cost_at_return=Decimal("100.00"),
        )
        Expense.objects.create(
            category=Expense.Category.UTILITIES, description="Dashboard electricity",
            amount=Decimal("75.00"), expense_date=today,
        )
        response = self.client.get(reverse("dashboard"))
        current_month = response.context["monthly_performance"][-1]
        self.assertEqual(current_month["revenue"], Decimal("200.00"))
        self.assertEqual(current_month["expenses"], Decimal("75.00"))

    def test_dashboard_is_admin_only(self):
        operator = get_user_model().objects.create_user(
            username="dashboard-operator", password="dashboard-operator-password",
        )
        from django.contrib.auth.models import Group
        group, _ = Group.objects.get_or_create(name="Inventory Operators")
        operator.groups.add(group)
        self.client.force_login(operator)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)
