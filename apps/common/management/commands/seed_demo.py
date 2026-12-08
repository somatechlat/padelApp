import logging
from datetime import time as dtime
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import BookingService
from apps.common.seed_helpers import seed_club_profile, seed_promo_banners
from apps.courts.models import Court, CourtSchedule, club_hours
from apps.events.models import Event, NewsPost, Tournament
from apps.notifications.models import Notification

logger = logging.getLogger(__name__)

DEMO_PASSWORD = "Andes12345!"


def seed_poster_bands(venue):
    """The club's real 'Horarios y Costos' poster, per person per hour.

    Lun-Vie 06:00-08:30 $6 - 09:00-16:30 $5 - 17:00-22:30 $8;
    Fin de semana 17:00-22:30 $6. Uncovered hours fall back to the court's
    base price. Idempotent: keyed by venue + name.
    """
    from apps.pricing.models import PriceRule

    bands = [
        ("Manana entre semana", PriceRule.Scope.WEEKDAYS, dtime(6, 0), dtime(8, 30), "6.00"),
        ("Valle entre semana", PriceRule.Scope.WEEKDAYS, dtime(9, 0), dtime(16, 30), "5.00"),
        ("Noche entre semana", PriceRule.Scope.WEEKDAYS, dtime(17, 0), dtime(22, 30), "8.00"),
        ("Noche fin de semana", PriceRule.Scope.WEEKEND, dtime(17, 0), dtime(22, 30), "6.00"),
    ]
    for name, scope, start, end, price in bands:
        PriceRule.objects.get_or_create(
            venue=venue,
            name=name,
            defaults={
                "scope": scope,
                "start_time": start,
                "end_time": end,
                "price": price,
                "priority": 20,
            },
        )


class Command(BaseCommand):
    help = "Seed an idempotent demo dataset: users, courts, events, tournaments, news, sample bookings."

    def handle(self, *args, **options):
        # ALLOW_DEMO_SEED is defined only in padel.settings.prod_local, so a
        # real production settings module cannot reach this branch. DEBUG alone
        # is not the right gate: the local-as-production mode runs DEBUG=False
        # on purpose and still needs demo data.
        if not settings.DEBUG and not getattr(settings, "ALLOW_DEMO_SEED", False):
            raise CommandError(
                "seed_demo creates users with a well-known password "
                f"({DEMO_PASSWORD}) and is disposable-env-only. "
                "Refusing to run with DEBUG=False and ALLOW_DEMO_SEED unset."
            )
        self.stdout.write(
            self.style.WARNING(
                "DISPOSABLE ENVIRONMENT ONLY: seed_demo writes demo users whose "
                f"password is the public constant {DEMO_PASSWORD}. Never run this "
                "against a real club database."
            )
        )
        User = get_user_model()
        created = {"users": 0, "courts": 0, "bookings": 0}

        def get_or_create_user(email, role, full_name, **extra):
            user, was_created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "role": role,
                    "language_code": "es",
                    "email_verified": True,
                    "status": "active",
                    **extra,
                },
            )
            if was_created:
                user.set_password(DEMO_PASSWORD)
                user.save()
                created["users"] += 1
            return user

        admin = get_or_create_user(
            "admin@andespadelclub.com",
            "superadmin",
            "Administrador Andes Padel",
            is_staff=True,
            is_superuser=True,
        )
        get_or_create_user("gerente@andespadelclub.com", "gerente", "Gerente Demo")
        get_or_create_user("recepcion@andespadelclub.com", "recepcionista", "Recepcion Demo")
        cliente = get_or_create_user("cliente@andespadelclub.com", "cliente", "Cliente Demo")
        get_or_create_user("jugador@andespadelclub.com", "cliente", "Jugadora Demo")

        venue = seed_club_profile()
        banners_created = seed_promo_banners()
        created["banners"] = banners_created
        for name, court_type, price in (
            ("Cancha Ambacar", Court.CourtType.TECHADA, "12.00"),
            ("Cancha 2", Court.CourtType.ABIERTA, "10.00"),
            ("Cancha 3", Court.CourtType.ABIERTA, "10.00"),
        ):
            court, was_created = Court.objects.get_or_create(
                venue=venue,
                name=name,
                defaults={"court_type": court_type, "price_base": price},
            )
            if was_created:
                created["courts"] += 1
            if court.schedules.filter(is_active=True).count() == 0:
                # The club's hours, never a literal: a seeded court opens when
                # the owner says the club opens.
                open_at, close_at = club_hours()
                for weekday in range(7):
                    CourtSchedule.objects.update_or_create(
                        court=court,
                        weekday=weekday,
                        defaults={"open_time": open_at, "close_time": close_at, "is_active": True},
                    )

        seed_poster_bands(venue)

        now = timezone.now()
        today = timezone.localdate()
        # ── 3 demo quedada events with categories ──
        Event.objects.get_or_create(
            title="Clinica de verano",
            defaults={
                "title_es": "Clínica de verano",
                "description_es": "Entrenamiento guiado para todos los niveles. Trae tu pala y ganas de mejorar.",
                "start_at": now + timedelta(days=5),
                "end_at": now + timedelta(days=5, hours=2),
                "location": "Cancha Ambacar",
                "category": Event.Category.QUEDADA,
                "status": Event.Status.PUBLISHED,
                "capacity": 16,
                "allow_registration": True,
                "created_by": admin,
            },
        )
        Event.objects.get_or_create(
            title="Torneo social mensual",
            defaults={
                "title_es": "Torneo social mensual",
                "description_es": "Día de partidos informales entre socios. Inscripción gratuita para todos los niveles.",
                "start_at": now + timedelta(days=12),
                "end_at": now + timedelta(days=12, hours=4),
                "location": "Complejo Andes Padel",
                "category": Event.Category.QUEDADA,
                "status": Event.Status.PUBLISHED,
                "capacity": 24,
                "allow_registration": True,
                "created_by": admin,
            },
        )
        Event.objects.get_or_create(
            title="Padel y amigos",
            defaults={
                "title_es": "Pádel y amigos",
                "description_es": "Quedada abierta para conocer nuevos jugadores. Parejas mixtas, ambiente relajado y premios sorpresa.",
                "start_at": now + timedelta(days=8, hours=2),
                "end_at": now + timedelta(days=8, hours=4),
                "location": "Cancha 2",
                "category": Event.Category.QUEDADA,
                "status": Event.Status.PUBLISHED,
                "capacity": 12,
                "allow_registration": True,
                "created_by": admin,
            },
        )

        Tournament.objects.get_or_create(
            name="Torneo Nocturno",
            defaults={
                "name_es": "Torneo Nocturno",
                "description_es": "Torneo de parejas por la noche. Premios para los finalistas.",
                "start_date": today + timedelta(days=7),
                "end_date": today + timedelta(days=14),
                "capacity": 8,
                "price": "15.00",
                "registration_deadline": now + timedelta(days=5),
                "status": Tournament.Status.OPEN,
                "created_by": admin,
            },
        )
        Tournament.objects.get_or_create(
            name="Torneo del Sabado",
            defaults={
                "name_es": "Torneo del Sábado",
                "description_es": "Torneo express de un dia.",
                "start_date": today + timedelta(days=30),
                "end_date": today + timedelta(days=31),
                "capacity": 16,
                "price": "0.00",
                "registration_deadline": now + timedelta(days=28),
                "status": Tournament.Status.OPEN,
                "created_by": admin,
            },
        )
        Tournament.objects.get_or_create(
            name="Liga interna",
            defaults={
                "name_es": "Liga interna",
                "description_es": "Liga interna de otono en curso.",
                "start_date": today - timedelta(days=10),
                "end_date": today + timedelta(days=50),
                "capacity": 32,
                "price": "0.00",
                "registration_deadline": now - timedelta(days=1),
                "status": Tournament.Status.IN_PROGRESS,
                "created_by": admin,
            },
        )

        NewsPost.objects.get_or_create(
            title="Reapertura de canchas",
            defaults={
                "title_es": "Reapertura de canchas",
                "body_es": "Las canchas renovadas ya estan disponibles para reserva.",
                "status": NewsPost.Status.PUBLISHED,
                "published_at": now - timedelta(days=2),
                "created_by": admin,
            },
        )
        NewsPost.objects.get_or_create(
            title="Nuevo horario de verano",
            defaults={
                "title_es": "Nuevo horario de verano",
                "body_es": "A partir del lunes abrimos una hora antes.",
                "status": NewsPost.Status.PUBLISHED,
                "published_at": now - timedelta(days=1),
                "created_by": admin,
            },
        )

        Notification.objects.filter(user=cliente).delete()
        court = Court.objects.first()
        booking_failures = 0
        for day_offset, start in ((1, dtime(18, 0)), (3, dtime(20, 0)), (5, dtime(17, 0))):
            day = today + timedelta(days=day_offset)
            if Booking.objects.filter(court=court, date=day, start_time=start).exists():
                continue
            try:
                booking = BookingService.hold(cliente, court, day, start, 60, players=4)
                BookingService.confirm(booking)
                created["bookings"] += 1
            except Exception:
                booking_failures += 1
                logger.exception("Failed to seed demo booking on %s at %s", day, start)

        self.stdout.write(
            self.style.SUCCESS(
                "Seed demo: "
                f"users={created['users']} courts={created['courts']} "
                f"bookings={created['bookings']} banners={created.get('banners', 0)} "
                f"booking_failures={booking_failures}. "
                f"Password for all demo users: {DEMO_PASSWORD}"
            )
        )
