// ignore: unused_import
import 'package:intl/intl.dart' as intl;
import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'Andes Pádel';

  @override
  String get appTagline => 'Book your padel court';

  @override
  String get login => 'Sign in';

  @override
  String get loginSubtitle => 'Sign in to book your court';

  @override
  String get email => 'Email';

  @override
  String get password => 'Password';

  @override
  String get loginButton => 'Sign in';

  @override
  String get noAccount => 'Don\'t have an account?';

  @override
  String get registerLink => 'Sign up';

  @override
  String get forgotPassword => 'Forgot your password?';

  @override
  String get register => 'Create account';

  @override
  String get registerSubtitle => 'Fill in your details to register';

  @override
  String get fullName => 'Full name';

  @override
  String get phone => 'Phone';

  @override
  String get acceptTerms => 'I accept the terms and conditions';

  @override
  String get registerButton => 'Create account';

  @override
  String get alreadyHaveAccount => 'Already have an account?';

  @override
  String get loginLink => 'Sign in';

  @override
  String get verify => 'Verify email';

  @override
  String get verifySubtitle => 'Enter the code we sent to your email';

  @override
  String get code => 'Verification code';

  @override
  String get verifyButton => 'Verify';

  @override
  String get resendCode => 'Resend code';

  @override
  String get resetPassword => 'Reset password';

  @override
  String get resetSubtitle => 'Enter your email and we\'ll send you a code';

  @override
  String get resetButton => 'Send code';

  @override
  String get resetConfirm => 'New password';

  @override
  String get resetConfirmSubtitle => 'Enter the code and your new password';

  @override
  String get confirmPassword => 'Confirm password';

  @override
  String get saveButton => 'Save';

  @override
  String get home => 'Home';

  @override
  String get homeWelcome => 'Hello';

  @override
  String get eventsEmpty => 'New meetups and events coming soon.';

  @override
  String get firstName => 'First name';

  @override
  String get lastName => 'Last name';

  @override
  String get birthDate => 'Date of birth';

  @override
  String get birthDateRequired => 'Select your date of birth';

  @override
  String get joinEvent => 'I\'m going';

  @override
  String get eventJoined => 'You\'re on the list!';

  @override
  String get eventLeft => 'You\'re no longer attending';

  @override
  String get eventGoing => 'You\'re going';

  @override
  String get eventFull => 'Full';

  @override
  String get fieldRequired => 'This field is required';

  @override
  String fieldRequiredNamed(String field) {
    return 'The field $field is required';
  }

  @override
  String get fieldTooShort => 'Minimum 2 characters';

  @override
  String get emailRequired => 'Enter your email';

  @override
  String get emailInvalid => 'Invalid email';

  @override
  String get emailAlreadyExists =>
      'This email is already registered. Taking you to password recovery.';

  @override
  String get passwordRequired => 'Enter your password';

  @override
  String get passwordTooShort => 'Password must be at least 8 characters';

  @override
  String get codeRequired => 'Enter the verification code';

  @override
  String get codeInvalid => 'Code must be 6 digits';

  @override
  String get skillLevel => 'Skill level';

  @override
  String get skillIniciacion => 'Beginner';

  @override
  String get skillIntermedio => 'Intermediate';

  @override
  String get skillAvanzado => 'Advanced';

  @override
  String get skillCompeticion => 'Competition';

  @override
  String get createMatch => 'Create match';

  @override
  String get openMatches => 'Open matches';

  @override
  String get joinMatch => 'Join';

  @override
  String get matchJoined => 'You joined the match';

  @override
  String get matchCreated => 'Match created. Your category was notified.';

  @override
  String get matchesEmpty => 'No open matches. Create the first one!';

  @override
  String get matchPlayers => 'Players';

  @override
  String get matchNotes => 'Notes (optional)';

  @override
  String get homeSubtitle => 'Find your court and book in seconds';

  @override
  String get bookNow => 'Book now';

  @override
  String get bookCourt => 'Book a court';

  @override
  String get upcomingEvents => 'Upcoming events';

  @override
  String get bookings => 'My bookings';

  @override
  String get navBookings => 'Bookings';

  @override
  String get navEvents => 'Events';

  @override
  String get navNotifications => 'Alerts';

  @override
  String get noBookings => 'You have no bookings yet';

  @override
  String get bookingStatus_confirmed => 'Confirmed';

  @override
  String get bookingStatus_pending => 'Pending';

  @override
  String get bookingStatus_cancelled => 'Cancelled';

  @override
  String get bookingStatus_held => 'On hold';

  @override
  String get bookingStatus_pendingPayment => 'Awaiting payment';

  @override
  String get bookingStatus_inProgress => 'In progress';

  @override
  String get bookingStatus_completed => 'Completed';

  @override
  String get bookingStatus_noShow => 'No-show';

  @override
  String get events => 'Events';

  @override
  String get tournaments => 'Tournaments';

  @override
  String get noEvents => 'No published events';

  @override
  String get news => 'News';

  @override
  String get registerNow => 'Sign up';

  @override
  String get capacity => 'Spots';

  @override
  String get partnerName => 'Partner\'s name';

  @override
  String get tournamentCategory => 'Category';

  @override
  String get tournamentCategoryRequired => 'Select a category';

  @override
  String get registerPending =>
      'Registration saved. Your payment is pending confirmation.';

  @override
  String get registerSuccess => 'Registration confirmed!';

  @override
  String get alreadyRegistered =>
      'You are already registered in this tournament';

  @override
  String get tournamentFull => 'Tournament full';

  @override
  String get registrationsClosed => 'Registrations closed';

  @override
  String get free => 'Free';

  @override
  String get registered => 'Registered';

  @override
  String get tournamentStatus_open => 'Registrations open';

  @override
  String get tournamentStatus_in_progress => 'In progress';

  @override
  String get tournamentStatus_closed => 'Closed';

  @override
  String get tournamentStatus_finished => 'Finished';

  @override
  String get tournamentStatus_draft => 'Draft';

  @override
  String get notifications => 'Notifications';

  @override
  String get noNotifications => 'You have no notifications';

  @override
  String get markRead => 'Mark as read';

  @override
  String get markAllRead => 'Mark all as read';

  @override
  String get unread => 'Unread';

  @override
  String get newBadge => 'New';

  @override
  String get profile => 'Profile';

  @override
  String get role => 'Role';

  @override
  String get language => 'Language';

  @override
  String get logout => 'Sign out';

  @override
  String get logoutConfirm => 'Are you sure you want to sign out?';

  @override
  String get deleteAccount => 'Delete account';

  @override
  String get deleteAccountConfirm =>
      'Delete your account? Your data will be anonymized. This cannot be undone.';

  @override
  String get deleteAccountDone => 'Your account has been deleted.';

  @override
  String get changePassword => 'Change password';

  @override
  String get changePasswordSubtitle =>
      'Enter your current password and choose a new one';

  @override
  String get currentPassword => 'Current password';

  @override
  String get currentPasswordRequired => 'Enter your current password';

  @override
  String get newPassword => 'New password';

  @override
  String get passwordsDontMatch => 'Passwords do not match';

  @override
  String get passwordChanged => 'Password updated. Please sign in again.';

  @override
  String get cancel => 'Cancel';

  @override
  String get confirm => 'Confirm';

  @override
  String get error => 'Something went wrong';

  @override
  String get networkError => 'Connection error. Check your internet.';

  @override
  String get invalidCredentials => 'Invalid credentials';

  @override
  String get accountLocked => 'Account temporarily blocked';

  @override
  String get accountInactive => 'Account not active';

  @override
  String get emailNotVerified => 'Verify your email before signing in';

  @override
  String get passwordMismatch => 'Passwords do not match';

  @override
  String get fillAllFields => 'Fill in all fields';

  @override
  String get acceptTermsRequired => 'You must accept the terms';

  @override
  String get loading => 'Loading...';

  @override
  String get retry => 'Retry';

  @override
  String get codeSent => 'We sent a code to your email';

  @override
  String get emailVerified => 'Email verified. You can sign in now.';

  @override
  String get success => 'Successful';

  @override
  String get sessionExpired => 'Your session expired. Sign in again.';

  @override
  String get stepCourt => 'Choose court';

  @override
  String get stepSchedule => 'Date and time';

  @override
  String get stepSummary => 'Summary';

  @override
  String get stepDone => 'Booked';

  @override
  String get next => 'Continue';

  @override
  String get back => 'Back';

  @override
  String get cancelBooking => 'Cancel booking';

  @override
  String get cancelBookingConfirm =>
      'Cancel this booking? This cannot be undone.';

  @override
  String get duration => 'Duration';

  @override
  String get players => 'Players';

  @override
  String get selectSlot => 'Select an available time';

  @override
  String get labelDate => 'Date';

  @override
  String get labelHour => 'Time';

  @override
  String get noAvailableSlots => 'No available times for that date';

  @override
  String get selectDate => 'Select a date';

  @override
  String get price => 'Price';

  @override
  String get total => 'Total';

  @override
  String get perHour => 'per hour';

  @override
  String get perPerson => 'per person';

  @override
  String get payTransfer => 'Pay by bank transfer';

  @override
  String get payCard => 'Pay by card';

  @override
  String get paymentMethod => 'Payment method';

  @override
  String get paymentSuccess => 'Booking confirmed!';

  @override
  String get paymentPending => 'Your payment has not been completed yet.';

  @override
  String get paymentError => 'Payment could not be processed. Try again.';

  @override
  String get slotTaken => 'That time is no longer available. Pick another.';

  @override
  String get minPlayers => 'Players';

  @override
  String get confirmedAt => 'Confirmed on';

  @override
  String get notificationSettings => 'Notification settings';

  @override
  String get save => 'Save';

  @override
  String get bookingReminder => 'Booking reminder';

  @override
  String get tournamentReminder => 'Tournament reminder';

  @override
  String get tournamentConfirmed => 'Registration confirmed';

  @override
  String get payments => 'Payments';

  @override
  String get marketing => 'Promotions and news';

  @override
  String get channelEmail => 'Email';

  @override
  String get channelPush => 'Push notifications';

  @override
  String get channelInApp => 'In-app notifications';

  @override
  String get timeNow => 'Now';

  @override
  String timeAgoMinutes(int minutes) {
    return '$minutes min ago';
  }

  @override
  String timeAgoHours(int hours) {
    return '$hours h ago';
  }

  @override
  String timeAgoDays(int days) {
    return '$days d ago';
  }

  @override
  String get timeYesterday => 'Yesterday';

  @override
  String get noNews => 'No news yet';

  @override
  String get role_cliente => 'Client';

  @override
  String get role_recepcionista => 'Receptionist';

  @override
  String get role_gerente => 'Manager';

  @override
  String get role_dueno => 'Owner';

  @override
  String get role_superadmin => 'Administrator';

  @override
  String homeGreeting(String name) {
    return 'Hello, $name';
  }

  @override
  String get findYourCourt => 'Find your court';

  @override
  String get seeAll => 'See all';

  @override
  String get availableCourts => 'Available courts';

  @override
  String get noCourtsAvailable => 'No courts available right now';

  @override
  String get courtType_techada => 'Indoor';

  @override
  String get courtType_abierta => 'Outdoor';

  @override
  String get hasLighting => 'With lighting';

  @override
  String get noLighting => 'No lighting';

  @override
  String get basePrice => 'Base price';

  @override
  String get viewDetails => 'View details';

  @override
  String get reserve => 'Book';

  @override
  String get today => 'Today';

  @override
  String get thisWeek => 'This week';

  @override
  String get paymentMethodSubtitle => 'Choose how you want to pay';

  @override
  String get payWithCard => 'Pay with card';

  @override
  String get payWithTransfer => 'Bank transfer';

  @override
  String get payWithCash => 'Pay at the venue';

  @override
  String get cardDescription => 'Debit or credit via Stripe';

  @override
  String get transferDescription => 'Make a transfer and upload your receipt';

  @override
  String get cashDescription => 'Pay at the venue when you arrive';

  @override
  String get transferInstructions => 'Transfer details';

  @override
  String get bankName => 'Bank';

  @override
  String get accountNumber => 'Account number';

  @override
  String get accountHolder => 'Account holder';

  @override
  String get beneficiaryCode => 'Beneficiary code';

  @override
  String get transferAmount => 'Amount to transfer';

  @override
  String get uploadProof => 'Upload receipt';

  @override
  String get uploadProofHint => 'Take photo or select from gallery';

  @override
  String get proofUploaded => 'Receipt uploaded';

  @override
  String get proofPending => 'Waiting for receipt confirmation';

  @override
  String get transferPending => 'Transfer pending verification';

  @override
  String get transferConfirmed => 'Transfer confirmed';

  @override
  String get transferRejected => 'Transfer rejected';

  @override
  String transferRejectedReason(String reason) {
    return 'Reason: $reason';
  }

  @override
  String get confirmTransfer => 'Confirm transfer';

  @override
  String get rejectTransfer => 'Reject transfer';

  @override
  String get rejectionReason => 'Rejection reason';

  @override
  String get maxFileSize => 'Max size: 5 MB';

  @override
  String get allowedFormats => 'Formats: JPEG, PNG';

  @override
  String get imageTooLarge => 'Image exceeds 5 MB';

  @override
  String get invalidFormat => 'Format not allowed. Use JPEG or PNG';

  @override
  String get proofUploadSuccess => 'Receipt uploaded successfully';

  @override
  String get proofUploadError => 'Error uploading receipt';

  @override
  String get camera => 'Camera';

  @override
  String get gallery => 'Gallery';

  @override
  String get send => 'Send receipt';

  @override
  String get bookingModified => 'Booking modified';

  @override
  String get noShowPenalty => 'No-show penalty';

  @override
  String get tournamentRegistered => 'Tournament registered';

  @override
  String get newsPublished => 'News published';

  @override
  String get durationMin => 'min';

  @override
  String get paymentProcessing => 'Processing payment...';

  @override
  String get tabQuedadas => 'Meetups';

  @override
  String get tabTorneos => 'Tournaments';

  @override
  String get tabLigas => 'Leagues';

  @override
  String get tabAcademia => 'Academy';

  @override
  String get noQuedadas => 'No meetups scheduled';

  @override
  String get noLigas => 'No active leagues';

  @override
  String get noAcademia => 'No classes available';

  @override
  String get reserveYourCourt => 'Book your court';

  @override
  String get reserveNow => 'Book now';

  @override
  String get clubContact => 'Club contact';

  @override
  String get clubInfo => 'Club information';

  @override
  String get openMaps => 'Open map';

  @override
  String get call => 'Call';

  @override
  String get write => 'Write';

  @override
  String get whatsapp => 'WhatsApp';

  @override
  String get instagram => 'Instagram';

  @override
  String get showPassword => 'Show password';

  @override
  String get hidePassword => 'Hide password';

  @override
  String get extraInfo => 'Additional information';

  @override
  String get stepDate => 'Pick a day';

  @override
  String get stepDuration => 'Duration';

  @override
  String get stepStartTime => 'Start time';

  @override
  String get freeSlotsOnlyHint =>
      'Only times with a free court (based on real occupancy).';

  @override
  String get noFreeSlotsForSelection =>
      'No free times for this day and duration. Try another day.';

  @override
  String get timeMorning => 'Morning';

  @override
  String get timeAfternoon => 'Afternoon';

  @override
  String get timeEvening => 'Evening';

  @override
  String freeCourtsCountOne(num count) {
    return '$count free';
  }

  @override
  String freeCourtsCountOther(num count) {
    return '$count free';
  }

  @override
  String get category_quedada => 'Social Match';

  @override
  String get category_torneo => 'Tournament';

  @override
  String get category_liga => 'League';

  @override
  String get category_academia => 'Academy';

  @override
  String get category_noticia => 'News';

  @override
  String get category_evento => 'Event';

  @override
  String get month_1 => 'Jan';

  @override
  String get month_2 => 'Feb';

  @override
  String get month_3 => 'Mar';

  @override
  String get month_4 => 'Apr';

  @override
  String get month_5 => 'May';

  @override
  String get month_6 => 'Jun';

  @override
  String get month_7 => 'Jul';

  @override
  String get month_8 => 'Aug';

  @override
  String get month_9 => 'Sep';

  @override
  String get month_10 => 'Oct';

  @override
  String get month_11 => 'Nov';

  @override
  String get month_12 => 'Dec';

  @override
  String get homeFeedTitle => 'Events & news';

  @override
  String spotsLeft(int count) {
    return '$count spots left';
  }

  @override
  String get soldOut => 'Sold out';

  @override
  String get pricePerPerson => 'Price per person';

  @override
  String get priceBreakdown => 'Price breakdown';

  @override
  String get breakdownRate => 'Rate';

  @override
  String get breakdownHours => 'Hours';

  @override
  String get breakdownBand => 'Time band';

  @override
  String get rememberMe => 'Remember me';

  @override
  String get levelLabel => 'Level';

  @override
  String get categoryLabel => 'Category';

  @override
  String get notSet => 'Not set';

  @override
  String get requestChange => 'Request level/category change';

  @override
  String get changeRequestTitle => 'Request level/category change';

  @override
  String get changeRequestReason => 'Reason';

  @override
  String get changeRequestReasonHint =>
      'Explain why you want to change your level or category';

  @override
  String get changeRequestSubmit => 'Send request';

  @override
  String get changeRequestSent =>
      'Request sent. The administrator will review it.';

  @override
  String get changeRequestRequired => 'Enter the reason for your request';

  @override
  String get levelMismatchMessage =>
      'You cannot sign up with your current level or category. If you think this is a mistake or you need an upgrade, contact the administrator.';

  @override
  String get acceptPolicies => 'I accept the cancellation policy';

  @override
  String get acceptPoliciesRequired =>
      'You must accept the cancellation policy';

  @override
  String get cancellationPolicies => 'Cancellation policy';

  @override
  String get deleteNotification => 'Delete notification';

  @override
  String get notificationDeleted => 'Notification deleted';

  @override
  String get paymentStatus_captured => 'Paid';

  @override
  String get paymentStatus_pending => 'Pending';

  @override
  String get paymentStatus_failed => 'Failed';

  @override
  String get paymentStatus_refunded => 'Refunded';

  @override
  String get bookingChannel => 'Channel';

  @override
  String get channel_app => 'App';

  @override
  String get channel_whatsapp => 'WhatsApp';

  @override
  String get channel_llamada => 'Phone';

  @override
  String get channel_mostrador => 'Front desk';

  @override
  String get emojiInsert => 'Insert emoji';

  @override
  String passwordTooShortMin(int min) {
    return 'Password must be at least $min characters';
  }

  @override
  String imageTooLargeMax(num size) {
    return 'The image exceeds the $size MB limit';
  }

  @override
  String maxFileSizeMb(num size) {
    return 'Maximum size: $size MB';
  }

  @override
  String ageNotAllowed(int age) {
    return 'You must be at least $age years old';
  }

  @override
  String get clubConfigError =>
      'Club configuration error — contact the administrator.';

  @override
  String get categoriesLoadError =>
      'The club categories could not be loaded — contact the administrator.';

  @override
  String get apiContractError =>
      'The server did not return the expected data — contact the administrator.';

  @override
  String get priceContractError =>
      'The server did not return the price breakdown — cannot continue. Contact the administrator.';

  @override
  String get feedLoadError => 'Events and news could not be loaded.';
}
