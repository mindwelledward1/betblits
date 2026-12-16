from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

URL = '/api/admin/business-finance/'


class BusinessFinanceTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.owner = U.objects.create_superuser('owner', 'o@x.com', 'Pass-word-123')
        self.staff = U.objects.create_user('staff', password='Pass-word-123', is_staff=True)
        self.c = APIClient()

    def test_only_the_owner(self):
        self.c.force_authenticate(self.staff)
        self.assertEqual(self.c.get(URL).status_code, 403)

    def test_capital_and_expense_give_net_profit(self):
        self.c.force_authenticate(self.owner)
        today = timezone.localdate().isoformat()
        r = self.c.post(URL, {'kind': 'capital', 'amount': '500', 'date': today}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['category'], 'Owner capital')
        self.c.post(URL, {'kind': 'expense', 'amount': '40.50', 'date': today, 'category': 'Server'}, format='json')
        d = self.c.get(URL + '?frame=today').data
        self.assertEqual((d['capital'], d['expenses'], d['net_profit']), ('500.00', '40.50', '-40.50'))
        self.assertEqual(len(d['entries']), 2)
        self.assertEqual(self.c.delete(f'{URL}{d["entries"][0]["id"]}/').status_code, 204)

    def test_bad_input(self):
        self.c.force_authenticate(self.owner)
        r = self.c.post(URL, {'kind': 'x', 'amount': '-1', 'date': ''}, format='json')
        self.assertEqual(set(r.data), {'kind', 'amount', 'date'})
