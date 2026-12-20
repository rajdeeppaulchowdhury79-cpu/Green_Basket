from django import forms

from .models import Customer, ProductReview


class ContactForm(forms.Form):
    name = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'w-100 form-control border-0 py-3 mb-4',
            'placeholder': 'Your Name',
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'w-100 form-control border-0 py-3 mb-4',
            'placeholder': 'Enter Your Email',
        }),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'w-100 form-control border-0 mb-4',
            'rows': 5,
            'cols': 10,
            'placeholder': 'Your Message',
        }),
    )


class ProductReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        choices=ProductReview.Rating.choices,
        coerce=int,
        widget=forms.RadioSelect(attrs={'class': 'shop-detail-review-rating-input'}),
    )
    comment = forms.CharField(
        required=False,
        label='Your review',
        widget=forms.Textarea(
            attrs={
                'class': 'form-control mb-2',
                'rows': 2,
                'placeholder': 'Your review (optional)',
            }
        ),
    )

    class Meta:
        model = ProductReview
        fields = ['rating', 'comment']
        labels = {'comment': 'Your review'}
        widgets = {
            'comment': forms.Textarea(
                attrs={
                    'class': 'form-control mb-2',
                    'rows': 2,
                    'placeholder': 'Your review',
                }
            ),
        }


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = [
            'first_name',
            'last_name',
            'address',
            'town_city',
            'state',
            'pincode',
            'mobile',
            'email',
            'order_notes',
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'House Number Street Name'}),
            'town_city': forms.TextInput(attrs={'class': 'form-control'}),
            'state': forms.Select(attrs={'class': 'form-select'}),
            'pincode': forms.TextInput(attrs={'class': 'form-control'}),
            'mobile': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'order_notes': forms.Textarea(attrs={'class': 'form-control', 'spellcheck': 'false', 'rows': '4', 'placeholder': 'Order Notes (Optional)'}),
        }


class CustomerProfileForm(CustomerForm):
    class Meta(CustomerForm.Meta):
        fields = [
            'first_name',
            'last_name',
            'address',
            'town_city',
            'state',
            'pincode',
            'mobile',
            'email',
            'profile_image',
        ]
        labels = {'profile_image': 'Profile photo'}
        widgets = {
            **CustomerForm.Meta.widgets,
            'profile_image': forms.FileInput(
                attrs={
                    'class': 'profile-photo-input visually-hidden',
                    'accept': 'image/*',
                }
            ),
        }
