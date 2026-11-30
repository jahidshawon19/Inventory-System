from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Issue, Product, Return


class InventoryPageTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="inventory-test-user",
            password="test-password-123",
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
        self.assertContains(response, "Return")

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
        self.assertRedirects(response, reverse("product_list"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 17)
        self.assertEqual(Issue.objects.filter(product=self.product).count(), 1)

    def test_return_product_increases_stock(self):
        response = self.client.post(
            reverse("return_product", args=[self.product.pk]),
            {"return_quantity": 2},
        )
        self.assertRedirects(response, reverse("product_list"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 22)
        self.assertEqual(Return.objects.filter(product=self.product).count(), 1)

    def test_product_list_requires_authentication(self):
        self.client.logout()
        response = self.client.get(reverse("product_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
