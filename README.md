## Live Demo
**[Visit GreenBasket Live](https://green-basket-d8lk.onrender.com)**  
*(Hosted on Render free tier — the first load may take ~50 seconds if the server is waking up from sleep.)*


# GreenBasket

Django e-commerce project with accounts, storefront, checkout/orders, Razorpay integration, and tests.

## How to Run Locally

1. Create and activate a virtual environment:
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate

2. Install dependencies:
   pip install -r requirements.txt

3. Create a .env file in the project root with your own secret keys (for example: SECRET_KEY, RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET).

4. Run database migrations:
   python manage.py migrate

5. Run tests to verify:
   python manage.py test

6. Start the development server:
   python manage.py runserver


