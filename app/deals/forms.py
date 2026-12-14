from django import forms

from contacts.models import Source

from .models import Deal


class NewDealForm(forms.Form):
    name = forms.CharField(max_length=200)
    email = forms.EmailField()
    phone = forms.CharField(max_length=50, required=False)
    company = forms.CharField(max_length=200, required=False)
    source = forms.ChoiceField(choices=Source.choices, initial=Source.MANUAL)
    value = forms.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False, label="Deal value")
    message = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4}), required=False, label="What do they need?"
    )


class DealForm(forms.ModelForm):
    class Meta:
        model = Deal
        fields = ["title", "value", "expected_close"]
        labels = {"value": "Deal value", "expected_close": "Expected close"}
        widgets = {"expected_close": forms.DateInput(attrs={"type": "date"})}


class NoteForm(forms.Form):
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Add a note, call summary or next step…"}))
    kind = forms.ChoiceField(
        choices=[("note", "Note"), ("call", "Call"), ("meeting", "Meeting")], initial="note", required=False
    )


class TaskForm(forms.Form):
    title = forms.CharField(max_length=300, widget=forms.TextInput(attrs={"placeholder": "e.g. Send the proposal"}))
    due = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
