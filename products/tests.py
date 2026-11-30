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
        self.assertRedirects(response, reverse("product_list"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    def test_operator_cannot_access_admin_features(self):
        self.client.force_login(self.operator)
        restricted_pages = [
            reverse("product_create"), reverse("product_update", args=[self.product.pk]),
            reverse("product_delete", args=[self.product.pk]), reverse("issue_history"),
            reverse("return_product", args=[self.product.pk]),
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
