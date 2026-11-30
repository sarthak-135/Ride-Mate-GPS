"""Every user-facing string, ready for i18n later.

Views must never contain literal user-facing text — import from here.
Slice 0 only defines strings the placeholder screens actually use; later
slices extend this module as screens are built.
"""


class Strings:
    APP_NAME = "RideMate"

    # Splash
    SPLASH_TAGLINE = "Ride together. Nobody gets left behind."

    # Auth
    AUTH_SIGN_UP = "Sign Up"
    AUTH_LOG_IN = "Log In"
    AUTH_EMAIL = "Email"
    AUTH_PASSWORD = "Password"
    AUTH_DISPLAY_NAME = "Display name"
    AUTH_VEHICLE_TYPE_BIKE = "Bike"
    AUTH_VEHICLE_TYPE_CAR = "Car"
    AUTH_CONTINUE_WITH_GOOGLE = "Continue with Google"
    AUTH_NO_ACCOUNT_YET = "No account yet?"
    AUTH_ALREADY_HAVE_ACCOUNT = "Already have an account?"
    # TODO(apple-sign-in): Apple Sign-In requires a paid Apple Developer
    # account — intentionally not built in v1. Do not add a fake button.

    # Home
    HOME_CREATE_RIDE = "Create Ride"
    HOME_CREATE_RIDE_DESC = "Plan a route and share a join code"
    HOME_JOIN_RIDE = "Join Ride"
    HOME_JOIN_RIDE_DESC = "Enter a 6-character code"
    HOME_ACTIVE_RIDE_BANNER = "Active ride in progress — tap to rejoin"

    # Drawer
    DRAWER_CREATE_RIDE = HOME_CREATE_RIDE
    DRAWER_JOIN_RIDE = HOME_JOIN_RIDE
    DRAWER_RIDE_HISTORY = "Ride History"
    DRAWER_ABOUT = "About This App"
    DRAWER_DONATE = "Donate"
    DRAWER_LOG_OUT = "Log Out"

    # Profile
    PROFILE_TITLE = "Rider Profile"
    PROFILE_DISPLAY_NAME = "Display Name"
    PROFILE_VEHICLE_TYPE = "Vehicle Type"
    PROFILE_VEHICLE_NAME = "Vehicle Model / Name"
    PROFILE_TOTAL_RIDES = "Total Rides"
    PROFILE_TOTAL_DISTANCE = "Total Distance"
    PROFILE_SAVE = "Save Changes"
    PROFILE_SAVED = "Profile updated successfully"

    # Create Ride
    CREATE_RIDE_TITLE = "Create Ride"
    CREATE_RIDE_NAME = "Ride Name"
    CREATE_RIDE_START = "Starting Point"
    CREATE_RIDE_DESTINATION = "Destination"
    CREATE_RIDE_USE_MY_LOCATION = "Use current location"
    CREATE_RIDE_SEARCH_PLACE = "Search place or address..."
    CREATE_RIDE_ADD_STOP = "Add Stop"
    CREATE_RIDE_SUGGESTED_STOPS = "Suggested Stops (Tap to add/remove)"
    CREATE_RIDE_OFFLINE_TOGGLE = "Download map for offline use"
    CREATE_RIDE_SUBMIT = "Create Ride & Generate Code"
    CREATE_RIDE_DOWNLOADING = "Downloading offline route corridor..."

    # Ride Created / Lobby
    RIDE_CREATED_TITLE = "Ride Created!"
    RIDE_CODE_LABEL = "Share this 6-character code with your group:"
    RIDE_COPY_CODE = "Copy Code"
    RIDE_CODE_COPIED = "Code copied to clipboard!"
    RIDE_MEMBERS_JOINED = "Members Joined"
    RIDE_START_RIDE = "Start Ride"
    RIDE_WAITING_FOR_HOST = "Waiting for host to start the ride..."

    # Join Ride
    JOIN_RIDE_TITLE = "Join Ride"
    JOIN_RIDE_CODE_HINT = "Enter 6-character code"
    JOIN_RIDE_REVIEW_TITLE = "Ride Overview"
    JOIN_RIDE_HOST_BY = "Hosted by"
    JOIN_RIDE_STOPS = "Planned Stops"
    JOIN_RIDE_CONFIRM = "Join Group Ride"
    JOIN_RIDE_FULL = "This ride has reached the maximum of 10 riders."
    JOIN_RIDE_NOT_FOUND = "No active ride found with that code."
    JOIN_RIDE_ENDED = "This ride has already ended."

    # Live Ride
    LIVE_RIDE_TITLE = "Live Ride"
    LIVE_RIDE_ETA = "ETA"
    LIVE_RIDE_SPEED = "Speed"
    LIVE_RIDE_DISTANCE_LEFT = "Remaining"
    LIVE_RIDE_LAST_SEEN = "last seen"
    LIVE_RIDE_STOPPING = "I'm Stopping"
    LIVE_RIDE_RESUMING = "Resuming Ride"
    LIVE_RIDE_SOS = "SOS Alert"
    LIVE_RIDE_LEAVE = "Leave Ride"
    LIVE_RIDE_END = "End Ride"
    LIVE_RIDE_OFFLINE_MODE = "Offline Mode (Cached Route)"

    # Alerts
    ALERT_LEFT_BEHIND = "{name} has fallen {dist} behind the group!"
    ALERT_SOS = "EMERGENCY: {name} raised an SOS!"
    ALERT_STOPPING = "{name} has pulled over / stopped."
    ALERT_STOP_REACHED = "Arrived at stop: {stop_name}"

    # Summary
    SUMMARY_TITLE = "Ride Summary"
    SUMMARY_MY_STATS = "My Performance"
    SUMMARY_GROUP_STATS = "Group Performance"
    SUMMARY_DISTANCE = "Distance Covered"
    SUMMARY_MOVING_TIME = "Moving Time"
    SUMMARY_STOPPED_TIME = "Halt / Stopped Time"
    SUMMARY_AVG_SPEED = "Average Speed"
    SUMMARY_MAX_SPEED = "Top Speed"
    SUMMARY_MEMBERS = "Riders in Group"
    SUMMARY_REWARDS_COMING_SOON = "Reward points & rider discounts — coming soon"

    # About
    ABOUT_TITLE = "About RideMate"
    ABOUT_TAGLINE = "Companion app for motorcycle and car group rides."
    ABOUT_AUTHOR = "Created by Sarthak"
    ABOUT_VERSION = "Version 0.1.0 (Open Source)"
    ABOUT_ATTRIBUTION = (
        "Tiles © Esri & contributors | Map data © OpenStreetMap contributors | "
        "Routing powered by OpenRouteService & OSRM"
    )

    # Donate
    DONATE_TITLE = "Support RideMate"
    DONATE_DESC = (
        "RideMate is 100% free and open-source. Support server costs and active development below:"
    )

    # Common
    COMING_SOON = "Coming soon"
    BACK = "Back"
    CANCEL = "Cancel"
    ERROR = "Error"
    LOADING = "Loading..."
