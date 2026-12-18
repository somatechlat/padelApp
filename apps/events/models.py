from django.conf import settings
from django.db import models
from django.utils import timezone


class Category(models.Model):
    """CATEGORIA de padel — catalogo COMPARTIDO por torneos y ligas (A1).

    Antes era ``TournamentCategory`` (solo torneos). El nombre del modelo cambia
    pero el catalogo es uno solo: torneos, ligas, inscripciones y el perfil del
    usuario apuntan aqui. El alias ``TournamentCategory`` se conserva para no
    romper los call sites existentes.
    """

    name = models.CharField(max_length=60, unique=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "categoria"
        verbose_name_plural = "categorias"
        ordering = ("order", "name")

    def __str__(self):
        return self.name


# Compat: the catalog used to be tournament-only.
TournamentCategory = Category


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        PUBLISHED = "published", "Publicado"
        CANCELLED = "cancelled", "Cancelado"

    # Historically named `Category` because `Event.category` meant the event
    # TYPE (quedada/liga/...). The field is now `event_type`; the inner class
    # keeps its name because seeds and clients reference `Event.Category.*`.
    class Category(models.TextChoices):
        QUEDADA = "quedada", "Quedada"
        TORNEO = "torneo", "Torneo"
        LIGA = "liga", "Liga"
        ACADEMIA = "academia", "Academia"
        NOTICIA = "noticia", "Noticia"

    EventType = Category

    class PublishedManager(models.Manager):
        def get_queryset(self):
            return super().get_queryset().filter(status=Event.Status.PUBLISHED)

    title = models.CharField(max_length=200)
    title_es = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    description_es = models.TextField(blank=True)
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    event_type = models.CharField(
        max_length=10, choices=Category.choices, default=Category.QUEDADA
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    # Quedadas RSVP: 0 = unlimited. Non-zero caps "Me apunto".
    capacity = models.PositiveIntegerField(default=0)
    allow_registration = models.BooleanField(default=True)
    image = models.ImageField(upload_to="events/%Y/%m/", blank=True, null=True)
    # B1b: categorias del catalogo compartido que acepta el evento (torneos
    # y ligas). Si las hay, elegir una es obligatorio al inscribirse (B2).
    categories = models.ManyToManyField(
        "events.Category", blank=True, related_name="events"
    )
    # A4: requisito de nivel del evento. Vacio = cualquier nivel. Cuando el
    # evento exige nivel, el del jugador debe coincidir EXACTAMENTE con el
    # exigido (se niega nivel mas bajo Y mas alto): ver
    # events.services.validate_player_eligibility.
    required_skill_level = models.ForeignKey(
        "users.SkillLevel",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="events_required",
    )
    # B7: aparece en el slider unico del home. B6: al agotarse se retira del
    # slider 48h despues de `sold_out_since` (o manualmente desde el admin).
    in_slider = models.BooleanField(default=True)
    sold_out_since = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="events_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()
    published = PublishedManager()

    class Meta:
        verbose_name = "evento"
        verbose_name_plural = "eventos"
        ordering = ("-created_at",)

    def __init__(self, *args, **kwargs):
        # Legacy kwarg: the event-type field was called `category` before the
        # shared catalog took that name. Old call sites (seed commands) still
        # pass `category=`; map it instead of exploding on unknown kwarg.
        if "category" in kwargs and "event_type" not in kwargs:
            kwargs["event_type"] = kwargs.pop("category")
        super().__init__(*args, **kwargs)

    @property
    def category(self):
        """Legacy alias for the event TYPE (pre-rename)."""
        return self.event_type

    @category.setter
    def category(self, value):
        self.event_type = value

    @property
    def attendee_count(self):
        return self.registrations.filter(status=EventRegistration.Status.GOING).count()

    @property
    def is_full(self):
        return self.capacity > 0 and self.attendee_count >= self.capacity

    @property
    def spots_left(self):
        """Cupos restantes. ``None`` = sin limite."""
        if self.capacity == 0:
            return None
        return max(self.capacity - self.attendee_count, 0)

    @property
    def sold_out(self):
        return self.capacity > 0 and self.attendee_count >= self.capacity

    @property
    def title_localized(self):
        return self.title_es or self.title

    @property
    def description_localized(self):
        return self.description_es or self.description

    def __str__(self):
        return self.title_localized


class EventRegistration(models.Model):
    """RSVP for Quedadas / events — admin-visible 'Me apunto' data."""

    class Status(models.TextChoices):
        GOING = "going", "Va a asistir"
        CANCELLED = "cancelled", "No asiste"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_registrations"
    )
    # B2: categoria elegida al inscribirse (obligatoria si el evento tiene).
    category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="event_registrations",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.GOING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "inscripcion a evento"
        verbose_name_plural = "inscripciones a eventos"
        constraints = [models.UniqueConstraint(fields=("event", "user"), name="uniq_event_user")]

    def __str__(self):
        return f"{self.user.email} -> {self.event} [{self.status}]"


class Tournament(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        OPEN = "open", "Inscripciones abiertas"
        CLOSED = "closed", "Inscripciones cerradas"
        IN_PROGRESS = "in_progress", "En curso"
        FINISHED = "finished", "Finalizado"

    name = models.CharField(max_length=200)
    name_es = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    description_es = models.TextField(blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    capacity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=8, decimal_places=2)
    # B12: precio de inscripcion POR PERSONA, visible en la app.
    price_per_person = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    registration_deadline = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    # B1b: categorias del catalogo compartido (mismo que ligas).
    categories = models.ManyToManyField(
        "events.Category", blank=True, related_name="tournaments"
    )
    # A4: requisito de nivel. Vacio = cualquier nivel.
    required_skill_level = models.ForeignKey(
        "users.SkillLevel",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tournaments_required",
    )
    # B6/B7/B9: slider, imagen y retiro automatico 48h tras agotarse.
    image = models.ImageField(upload_to="tournaments/%Y/%m/", blank=True, null=True)
    in_slider = models.BooleanField(default=True)
    sold_out_since = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="tournaments_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "torneo"
        verbose_name_plural = "torneos"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="chk_tournament_date_order",
            ),
            models.CheckConstraint(
                condition=models.Q(capacity__gt=0),
                name="chk_tournament_capacity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="chk_tournament_price_non_negative",
            ),
        ]

    @property
    def name_localized(self):
        return self.name_es or self.name

    @property
    def description_localized(self):
        return self.description_es or self.description

    @property
    def confirmed_count(self):
        return TournamentRegistration.objects.filter(
            tournament=self, status=TournamentRegistration.Status.CONFIRMED
        ).count()

    @property
    def used_slots(self):
        """Inscripciones que ocupan cupo: pendientes de pago + confirmadas."""
        return TournamentRegistration.objects.filter(
            tournament=self,
            status__in=(
                TournamentRegistration.Status.PENDING_PAYMENT,
                TournamentRegistration.Status.CONFIRMED,
            ),
        ).count()

    @property
    def spots_left(self):
        return max(self.capacity - self.used_slots, 0)

    @property
    def sold_out(self):
        return self.used_slots >= self.capacity

    def close_if_deadline_passed(self):
        if self.status == Tournament.Status.OPEN and timezone.now() > self.registration_deadline:
            self.status = Tournament.Status.CLOSED
            self.save(update_fields=["status"])
            return True
        return False

    def __str__(self):
        return self.name_localized


class TournamentRegistration(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Pendiente de pago"
        CONFIRMED = "confirmed", "Confirmado"
        CANCELLED = "cancelled", "Cancelado"

    tournament = models.ForeignKey(
        Tournament, on_delete=models.CASCADE, related_name="registrations"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tournament_registrations"
    )
    category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="registrations",
    )
    partner_name = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "inscripcion a torneo"
        verbose_name_plural = "inscripciones a torneos"
        constraints = [
            models.UniqueConstraint(fields=("tournament", "user"), name="uniq_tournament_user")
        ]

    def __str__(self):
        return f"{self.user.email} -> {self.tournament.name_localized}"


class OpenMatch(models.Model):
    """Client-created 'armar partido' — notifies everyone in the same category."""

    class Status(models.TextChoices):
        OPEN = "open", "Abierto"
        FULL = "full", "Completo"
        CANCELLED = "cancelled", "Cancelado"

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="open_matches_created",
    )
    skill_level = models.ForeignKey(
        "users.SkillLevel",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="open_matches",
    )
    date = models.DateField()
    start_time = models.TimeField()
    duration_minutes = models.PositiveIntegerField(default=90)
    max_players = models.PositiveIntegerField(default=4)
    notes = models.CharField(max_length=280, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "partido abierto"
        verbose_name_plural = "partidos abiertos"
        ordering = ("date", "start_time")

    @property
    def players_count(self):
        return self.players.count()

    def __str__(self):
        level = self.skill_level.name if self.skill_level_id else "-"
        return f"Partido {self.date} {self.start_time} ({level})"


class OpenMatchPlayer(models.Model):
    match = models.ForeignKey(OpenMatch, on_delete=models.CASCADE, related_name="players")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="open_match_players",
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "jugador de partido"
        verbose_name_plural = "jugadores de partido"
        constraints = [
            models.UniqueConstraint(fields=("match", "user"), name="uniq_openmatch_user")
        ]

    def __str__(self):
        return f"{self.user.email} -> {self.match_id}"


class NewsPost(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        PUBLISHED = "published", "Publicado"

    title = models.CharField(max_length=200)
    title_es = models.CharField(max_length=200, blank=True)
    # B11: resumen corto para la card + imagen obligatoria + enlace opcional.
    summary = models.CharField(max_length=300, blank=True)
    body = models.TextField(blank=True)
    body_es = models.TextField(blank=True)
    image = models.ImageField(upload_to="news/%Y/%m/", blank=True, null=True)
    link_url = models.URLField(blank=True)
    in_slider = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    # published_at: momento en que la noticia se hace visible (hora controlada;
    # puede estar en el futuro = programada). announced_at marca cuando se
    # envio el aviso a los usuarios (para no repetirlo en las tareas).
    published_at = models.DateTimeField(null=True, blank=True)
    announced_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="news_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "noticia"
        verbose_name_plural = "noticias"
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        # A published news post is always stamped: visibility is
        # `status == published AND published_at <= now`.
        if self.status == self.Status.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"published_at"}
        super().save(*args, **kwargs)

    @property
    def title_localized(self):
        return self.title_es or self.title

    @property
    def body_localized(self):
        return self.body_es or self.body

    @property
    def is_due(self):
        """Visible al publico: publicada y con hora de publicacion alcanzada."""
        return self.status == self.Status.PUBLISHED and (
            self.published_at is None or self.published_at <= timezone.now()
        )

    def publish(self):
        """Publica AHORA (sin fan-out: los avisos viven en ``NewsService``)."""
        self.status = self.Status.PUBLISHED
        self.published_at = timezone.now()
        self.save(update_fields=["status", "published_at"])

    def __str__(self):
        return self.title_localized


class ChangeRequest(models.Model):
    """Solicitud del usuario para cambiar su NIVEL o su CATEGORIA (A3).

    Nunca auto-upgrade: el usuario escribe una razon y solo el admin aprueba
    (la aprobacion aplica el cambio y lo notifica).
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        APPROVED = "approved", "Aprobada"
        REJECTED = "rejected", "Rechazada"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="change_requests",
    )
    requested_skill_level = models.ForeignKey(
        "users.SkillLevel",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="change_requests",
    )
    requested_category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="change_requests",
    )
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="change_requests_handled",
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "solicitud de cambio"
        verbose_name_plural = "solicitudes de cambio"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user.email} [{self.status}]"
