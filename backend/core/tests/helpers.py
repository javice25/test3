from django.utils import timezone

from core.models import Membership, Organization, User


PASSWORD = "BuildSight-Test-Password-824!"


def verified_user(email, **kwargs):
    return User.objects.create_user(
        email=email,
        password=kwargs.pop("password", PASSWORD),
        email_verified_at=timezone.now(),
        **kwargs,
    )


def workspace_for(user, name, role=Membership.Role.OWNER):
    organization = Organization.objects.create(name=name)
    Membership.objects.create(
        organization=organization,
        user=user,
        role=role,
    )
    return organization


def parcel_payload(
    *,
    name="Cedar Ridge",
    address="1250 Cedar Avenue",
    city="Austin",
    state="TX",
    postal_code="78701",
):
    return {
        "name": name,
        "description": "Manual parcel opportunity",
        "parcel": {
            "address_line1": address,
            "address_line2": "",
            "city": city,
            "state": state,
            "postal_code": postal_code,
            "county": "Travis",
            "parcel_number": "PID-1001",
            "lot_size_acres": "8.2500",
            "asking_price": "1450000.00",
            "latitude": "30.267200",
            "longitude": "-97.743100",
            "zoning_code": "SF-3",
            "notes": "Entered manually.",
        },
    }


def rent_scenario_payload(opportunity_id, *, name="Base Rent"):
    return {
        "opportunity": str(opportunity_id),
        "name": name,
        "strategy": "rent",
        "land_cost": "100000.00",
        "number_of_units": 10,
        "hard_cost_per_unit": "200000.00",
        "infrastructure_cost": "300000.00",
        "soft_cost_percentage": "10.0000",
        "other_project_costs": "70000.00",
        "monthly_rent_per_unit": "3000.00",
        "vacancy_rate": "5.0000",
        "operating_expense_percentage": "30.0000",
        "cap_rate": "6.0000",
        "loan_amount": "2000000.00",
        "interest_rate": "6.0000",
        "amortization_months": 360,
    }


def sell_scenario_payload(opportunity_id, *, name="Base Sell"):
    return {
        "opportunity": str(opportunity_id),
        "name": name,
        "strategy": "sell",
        "land_cost": "100000.00",
        "number_of_units": 10,
        "hard_cost_per_unit": "200000.00",
        "infrastructure_cost": "300000.00",
        "soft_cost_percentage": "10.0000",
        "other_project_costs": "70000.00",
        "sale_price_per_unit": "400000.00",
        "selling_cost_percentage": "6.0000",
    }
