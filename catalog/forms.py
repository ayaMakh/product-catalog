from django import forms


class ProductFilterForm(forms.Form):
    description = forms.CharField(
        required=False,
        label="Search product descriptions",
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "e.g. chicken"}),
    )
