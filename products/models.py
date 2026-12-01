from django.conf import settings
from django.db import models
from django.utils import timezone


class Product(models.Model):
    name = models.CharField(max_length=100)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2, editable=False)
    created_date = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.total_price = self.unit_price * self.quantity
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Issue(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    issued_quantity = models.PositiveIntegerField()
    unit_price_at_issue = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    unit_cost_at_issue = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    issued_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Issue - {self.product.name}"


class Return(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    return_quantity = models.PositiveIntegerField()
    unit_price_at_return = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    unit_cost_at_return = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    return_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Return - {self.product.name}"


class Expense(models.Model):
    class Category(models.TextChoices):
        RENT = "Rent", "Rent"
        SALARY = "Salary", "Salary"
        UTILITIES = "Utilities", "Utilities"
        TRANSPORT = "Transport", "Transport"
        MAINTENANCE = "Maintenance", "Maintenance"
        MARKETING = "Marketing", "Marketing"
        OTHER = "Other", "Other"

    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    description = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField(default=timezone.localdate)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-expense_date", "-created_at"]

    def __str__(self):
        return f"{self.category}: {self.amount}"
