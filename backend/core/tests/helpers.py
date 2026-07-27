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
