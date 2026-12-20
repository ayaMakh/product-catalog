from django import forms

from .models import Category, Tag


class ProductFilterForm(forms.Form):
    description = forms.CharField(
        required=False,
        label="Search product descriptions",
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "e.g. chicken"}),
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.active(),
        required=False,
        empty_label="All categories",
        error_messages={"invalid_choice": "Choose an available category."},
    )
    tags = forms.ModelMultipleChoiceField(
        queryset=Tag.objects.active(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        error_messages={
            "invalid_choice": "Choose only available tags.",
            "invalid_pk_value": "Choose only available tags.",
        },
    )
