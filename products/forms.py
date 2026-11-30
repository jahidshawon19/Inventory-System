from django import forms
from .models import Product, Issue, Return

TAILWIND_INPUT = (
    "block w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 "
    "text-sm text-slate-800 outline-none transition placeholder:text-slate-400 "
    "focus:border-blue-500 focus:bg-white focus:ring-4 focus:ring-blue-500/10"
)

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'unit_price', 'quantity']
        widgets = {
            'name': forms.TextInput(attrs={'class': TAILWIND_INPUT, 'placeholder': 'Enter product name'}),
            'unit_price': forms.NumberInput(attrs={'class': TAILWIND_INPUT, 'placeholder': 'Enter unit price', 'min': '0', 'step': '0.01'}),
            'quantity': forms.NumberInput(attrs={'class': TAILWIND_INPUT, 'placeholder': 'Enter available quantity', 'min': '0'}),
        }

class IssueForm(forms.ModelForm):
    class Meta:
        model = Issue
        fields = ['issued_quantity']
        widgets = {
            'issued_quantity': forms.NumberInput(attrs={'class': TAILWIND_INPUT, 'placeholder': 'Enter issue quantity', 'min': '1'}),
        }

class ReturnForm(forms.ModelForm):
    class Meta:
        model = Return
        fields = ['return_quantity']
        widgets = {
            'return_quantity': forms.NumberInput(attrs={'class': TAILWIND_INPUT, 'placeholder': 'Enter return quantity', 'min': '1'}),
        }


from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model


class CreateInventoryUserForm(UserCreationForm):
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"class": TAILWIND_INPUT, "placeholder": "name@example.com"}),
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs.update({"class": TAILWIND_INPUT})
        self.fields["username"].widget.attrs["placeholder"] = "Choose a username"
        self.fields["password1"].widget.attrs["placeholder"] = "Create a password"
        self.fields["password2"].widget.attrs["placeholder"] = "Confirm the password"
