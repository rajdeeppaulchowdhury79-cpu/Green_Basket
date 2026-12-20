from django.test import TestCase
from django.contrib.auth.models import User
from django.core import mail
from django.urls import reverse
from django.test import override_settings
import re
import time


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="fresh-customer",
            email="customer@example.com",
            password="Original-password-384!",
            first_name="Fresh",
            last_name="Customer",
        )

    def request_code(self):
        response = self.client.post(
            reverse("password_reset_request"),
            {"email": self.user.email},
        )
        self.assertRedirects(response, reverse("password_reset_verify"))
        self.assertEqual(len(mail.outbox), 1)
        return re.search(r"\b(\d{6})\b", mail.outbox[0].body).group(1)

    def test_password_reset_email_has_personalized_html_and_plain_text(self):
        otp = self.request_code()
        email = mail.outbox[0]
        html_message = email.alternatives[0][0]

        self.assertIn("Hi Fresh Customer", email.body)
        self.assertIn(f"Your GreenBasket OTP is {otp}", email.body)
        self.assertIn("Hi Fresh Customer", html_message)
        self.assertIn(f">{otp}<", html_message)
        self.assertIn("background-image", html_message)
        self.assertIn("http://testserver/static/img/hero-img.jpg", html_message)
        self.assertIn("#81C408", html_message)

    def test_password_reset_changes_password_after_valid_code(self):
        self.assertEqual(
            self.client.get(reverse("password_reset_request")).status_code,
            200,
        )
        otp = self.request_code()
        self.assertEqual(
            self.client.get(reverse("password_reset_verify")).status_code,
            200,
        )
        response = self.client.post(reverse("password_reset_verify"), {"otp": otp})
        self.assertRedirects(response, reverse("password_reset_confirm"))
        response = self.client.get(reverse("password_reset_confirm"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_reset_confirm.html")

        response = self.client.post(
            reverse("password_reset_confirm"),
            {
                "new_password1": "A-new-strong-password-9842!",
                "new_password2": "A-new-strong-password-9842!",
            },
        )

        self.assertRedirects(response, reverse("home"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("A-new-strong-password-9842!"))
        self.assertFalse(self.client.session.get("password_reset_user_id"))

    def test_incorrect_code_does_not_allow_password_change(self):
        otp = self.request_code()
        incorrect_otp = "000001" if otp != "000001" else "000002"
        response = self.client.post(
            reverse("password_reset_verify"),
            {"otp": incorrect_otp},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "That code is incorrect")
        self.assertNotIn(
            "password_reset_verified_at",
            self.client.session,
        )

    def test_expired_code_cannot_be_used(self):
        otp = self.request_code()
        session = self.client.session
        session["password_reset_otp_sent_at"] = int(time.time()) - 601
        session.save()

        response = self.client.post(reverse("password_reset_verify"), {"otp": otp})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This code has expired")
        self.assertNotIn("password_reset_user_id", self.client.session)

    def test_unknown_email_does_not_send_email(self):
        response = self.client.post(
            reverse("password_reset_request"),
            {"email": "unknown@example.com"},
        )

        self.assertRedirects(response, reverse("password_reset_verify"))
        self.assertEqual(len(mail.outbox), 0)
