import pytest
import json
from playwright.sync_api import sync_playwright

def test_get_filtered_plans():

    enrollment_id = "eyJpdiI6IjF5b2tGNkpkOGNycDBhRnQ5c21IZlE9PSIsInZhbHVlIjoibWFRenJQaHFyaGdUbENIUnRMN3dMZz09IiwibWFjIjoiYWFhMDJhNGM1MjRjY2QxYzY3YjRmMTAyNjA4ZTA1ZTRhM2NmZDQ1MGM5NjE2Y2RhODFmODYyMjNkNGZkY2JiOSJ9"
    authorization = "Basic 91e8eafdc842cd36769f7537ee0ebca282375302a075f7b2522619030201c5ce"
    plans_url = "https://qa-benefit-store-api.corenroll.com/api/v1/get-filtered-plans"
    pricing_url = "https://qa-benefit-store-api.corenroll.com/api/v1/get-plan-pricing-detail"
    cart_url="https://qa-benefit-store-api.corenroll.com/api/v1/add-plan-to-cart"
    cart_total_url = "https://qa-benefit-store-api.corenroll.com/api/v1/get-cart-amount"

    with sync_playwright() as p:

        request = p.request.new_context(extra_http_headers={"Authorization": authorization,"Accept": "application/json"})
        response = request.get(plans_url,params={"enrollment_id": enrollment_id})

        print("Plans API Status:", response.status)
        assert response.status == 200

        response_json = response.json()
        assert response_json["status"] == "success"

        plans = response_json["data"]["result"]

        #no need to print all 50 plan na so 5 make it easy to see in cmd
        limit = 5

        print(f"\nTotal plans: {len(plans)}")
        print(f"Printing first {limit} plans:\n")

        for i, plan in enumerate(plans[:limit], start=1):
                print(f"{i}. Plan Category: {plan['plan_category']}")
                print(f"   Plan Name: {plan['plan_name']}")
                print(f"   Plan ID: {plan['plan_id']}\n")

        cart_total_response = request.get(cart_total_url,params={"enrollment_id": enrollment_id})
        cart_total_json = cart_total_response.json()
        total = cart_total_json["data"]["result"]
        print(f"\nTotal Cart Amount: ${total}")


            # Select the plan you want 
        selected_plan = plans[5]
        plan_id = selected_plan["plan_id"]

        print("Selected Plan:", selected_plan["plan_name"])
        pricing_response = request.get(pricing_url,params={"pid": plan_id,"enrollment_id": enrollment_id})

        pricing_json = pricing_response.json()
        assert pricing_json["status"] == "success"

        print("\nPricing Type:", pricing_json["tier_pricing_type"])
        print("\nTier Pricing:")

        for pricing in pricing_json["tier_pricing"]:
                print(
                    f" Tier: {pricing['plan_tier']} "
                    f"| Price: ${pricing['plan_price']}"
                )

        selected_plan = plans[1]
        plan_id = selected_plan["plan_id"]

        print("Selected Plan:", selected_plan["plan_name"])
        pricing_response = request.get(pricing_url,params={"pid": plan_id,"enrollment_id": enrollment_id})

        pricing_json = pricing_response.json()
        assert pricing_json["status"] == "success"

        print("\nPricing Type:", pricing_json["tier_pricing_type"])
        print("\nTier Pricing:")

        for pricing in pricing_json["tier_pricing"]:
                print(
                    f"Tier: {pricing['plan_tier']} "
                    f"| Price: ${pricing['plan_price']}"
                )



        cart_payload = {"enrollment_id": enrollment_id,"plan_id": plan_id,"plan_pricing_id": plan_id}
        cart_response = request.post(cart_url,data=cart_payload)

        print("\nAdd to Cart Response:")
        print(f"\n Plan Category: {plan['plan_category']}")
        print(f"   Plan Name: {plan['plan_name']}\n")
        print(f"Tier: {pricing['plan_tier']} "f"| Price: ${pricing['plan_price']}")

        print("\nPlan successfully added to cart!")
        print("\nAdd to Cart API Status:", cart_response.status)

        cart_total_response = request.get(cart_total_url,params={"enrollment_id": enrollment_id})
        cart_total_json = cart_total_response.json()
        total = cart_total_json["data"]["result"]
        print(f"\nTotal Cart Amount: ${total}")

        request.dispose()