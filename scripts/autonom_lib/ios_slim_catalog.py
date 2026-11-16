"""Background services of the iOS Simulator that can be switched off to save memory.

Pure data for the simulator slim command. The runtime of iOS 27.3 loads several hundred services
and an app under test uses few of them. We listed them with Apple's own tools, noted what each one
is for and what it costs, and then switched them off on simulators of our own: area by area, and
finally all of them together. After each step a script checked a small test app and the usual
testing tools: starting, installing, touching, typing, links, web pages, push, media, permissions.

CATEGORIES  areas that may be switched off. Every label here was off in at least one run that
            passed, apart from checks of the very thing the service provides. `optimized` marks
            what the default preset switches off; `measured_mb` is the memory the area holds on
            a settled simulator, helpers included.
FEATURES    services that must stay on for an app that uses a capability. Where a simulator
            cannot show the capability, the labels follow from the links between Apple's libraries.
PAIRS       services that go wrong when they run and the second one is off. A category holds both
            or neither; a single id in `keep`, `disable` or `enable` can still split them.
PROTECTED   services that must stay on, each with the failure we saw without it.

Services missing from this file were not tried and are never touched.
"""

MEASURED_ON = "iOS 27.3"

CATEGORIES = [
    {
        "id": "siri",
        "name": "Siri, dictation and voice assets",
        "summary": (
            "Runs the Siri assistant, its speech and language models and the store of extra "
            "voices. Without them an app that asks for access to Siri gets no answer; the built-in "
            "voice still speaks."
        ),
        "measured_mb": 103,
        "optimized": True,
        "labels": [
            "com.apple.accessibility.axassetsd",
            "com.apple.assetsubscriptiond",
            "com.apple.assistant_cdmd",
            "com.apple.assistant_service",
            "com.apple.assistantd",
            "com.apple.corespeechd",
            "com.apple.siriinferenced",
            "com.apple.siriknowledged",
            "com.apple.sirittsd",
            "com.apple.voicebankingd",
            "com.apple.voiced",
        ],
    },
    {
        "id": "app-intents",
        "name": "Shortcuts and App Intents",
        "summary": (
            "Keeps the index of actions that apps offer and runs shortcuts. Without them an app "
            "cannot donate its App Intents."
        ),
        "measured_mb": 43,
        "optimized": True,
        "labels": [
            "com.apple.linkd",
            "com.apple.remoteappintentsd",
            "com.apple.siriactionsd",
            "com.apple.toolkitd",
        ],
    },
    {
        "id": "apple-intelligence",
        "name": "Apple Intelligence",
        "summary": (
            "Loads language and image models and answers requests to them. Without them Foundation "
            "Models requests fail."
        ),
        "measured_mb": 84,
        "optimized": True,
        "labels": [
            "com.apple.GenerativeFunctions.agentstored",
            "com.apple.generativeexperiencesd",
            "com.apple.imageplaygroundd",
            "com.apple.intelligencecontextd",
            "com.apple.intelligenceflowd",
            "com.apple.mlhostd",
            "com.apple.mlruntimed",
            "com.apple.modelcatalogd",
            "com.apple.modelmanagerd",
            "com.apple.textunderstandingd",
        ],
    },
    {
        "id": "suggestions",
        "name": "Learned habits and suggestions",
        "summary": (
            "Records how the device is used and derives suggestions about people, places and "
            "events. No check in our test app noticed their absence."
        ),
        "measured_mb": 31,
        "optimized": True,
        "labels": [
            "com.apple.biomed",
            "com.apple.biomesyncd",
            "com.apple.intelligenceplatformd",
            "com.apple.intelligencetasksd",
            "com.apple.knowledgeconstructiond",
            "com.apple.peopled",
            "com.apple.proactiveeventtrackerd",
            "com.apple.routined",
        ],
    },
    {
        "id": "search",
        "name": "Spotlight search",
        "summary": (
            "Indexes content, picks facts out of it and answers searches on the Home Screen and in "
            "apps. Without them an app cannot add items to the Core Spotlight index, and the "
            "document picker shows an error in place of the recent documents."
        ),
        "measured_mb": 54,
        "optimized": True,
        "labels": [
            "com.apple.fileindexerd",
            "com.apple.hybridsearchd",
            "com.apple.parsec-fbf",
            "com.apple.parsecd",
            "com.apple.searchd",
            "com.apple.spotlightknowledged",
            "com.apple.spotlightknowledged.updater",
            "com.apple.suggestd",
        ],
    },
    {
        "id": "widgets",
        "name": "Widgets and Live Activities",
        "summary": (
            "Draws widgets, controls and Live Activities, most of them in extension processes of "
            "their own. Without them widgets stay blank and Live Activities do not start."
        ),
        "measured_mb": 91,
        "optimized": True,
        "labels": [
            "com.apple.chronod",
            "com.apple.liveactivitiesd",
            "com.apple.replicatord",
        ],
    },
    {
        "id": "wallpaper",
        "name": "Wallpaper and Lock Screen posters",
        "summary": (
            "Renders the pictures behind the Home Screen and the Lock Screen. Without it the last "
            "picture stays, or a black background if there never was one."
        ),
        "measured_mb": 77,
        "optimized": True,
        "labels": [
            "com.apple.PosterBoard",
        ],
    },
    {
        "id": "purchases",
        "name": "App Store and in-app purchases",
        "summary": (
            "Handles App Store requests, the store account and in-app purchases. Without them "
            "StoreKit loads no products and knows no storefront."
        ),
        "measured_mb": 44,
        "optimized": False,
        "labels": [
            "com.apple.amsaccountsd",
            "com.apple.amsengagementd",
            "com.apple.appstored",
            "com.apple.itunesstored",
            "com.apple.storekitd",
        ],
    },
    {
        "id": "store-extras",
        "name": "App Clips, Apple ads and store promotions",
        "summary": (
            "Fetches App Clips, advertising and promotions of the store. Our test app has no App "
            "Clip and noticed nothing."
        ),
        "measured_mb": 28,
        "optimized": True,
        "labels": [
            "com.apple.BarcodeSupport.BarcodeNotificationService",
            "com.apple.ClipServices.clipserviced",
            "com.apple.amsondevicestoraged",
            "com.apple.ap.adprivacyd",
            "com.apple.ap.promotedcontentd",
            "com.apple.jetpackassetd",
            "com.apple.managedappdistributiond",
        ],
    },
    {
        "id": "wallet",
        "name": "Wallet and Apple Pay",
        "summary": (
            "Keeps cards, passes, orders and digital IDs. Without them an app is told that passes "
            "cannot be added, and FinanceKit requests fail."
        ),
        "measured_mb": 25,
        "optimized": True,
        "labels": [
            "com.apple.coreidvd",
            "com.apple.financed",
            "com.apple.finhealthd",
            "com.apple.idcredd",
            "com.apple.merchantd",
            "com.apple.passd",
        ],
    },
    {
        "id": "health",
        "name": "Health and fitness",
        "summary": (
            "Owns the health database and what is built on it: activity rings, coaching and "
            "workouts. Without them HealthKit requests fail."
        ),
        "measured_mb": 36,
        "optimized": True,
        "labels": [
            "com.apple.activityawardsd",
            "com.apple.activitysharingd",
            "com.apple.fitcore",
            "com.apple.fitcore.session",
            "com.apple.fitnesscoachingd",
            "com.apple.fitnessintelligenced",
            "com.apple.healthappd",
            "com.apple.healthcontentd",
            "com.apple.healthd",
            "com.apple.healtheventsd",
            "com.apple.healthrecordsd",
            "com.apple.sensorkitd",
        ],
    },
    {
        "id": "home",
        "name": "Home and HomeKit",
        "summary": (
            "Runs accessories, scenes and automations of the home. Without them HomeKit does not "
            "answer."
        ),
        "measured_mb": 30,
        "optimized": True,
        "labels": [
            "com.apple.announced",
            "com.apple.homed",
            "com.apple.homeeventsd",
        ],
    },
    {
        "id": "icloud-data",
        "name": "iCloud data",
        "summary": (
            "Syncs CloudKit databases, key-value storage and iCloud Drive. Without them CloudKit "
            "reports that the service is unavailable and the key-value store does not save."
        ),
        "measured_mb": 27,
        "optimized": True,
        "labels": [
            "com.apple.bird",
            "com.apple.cksharingmanagementd",
            "com.apple.cloudd",
            "com.apple.cloudsettingssyncagent",
            "com.apple.featureaccessd",
            "com.apple.icloudsubscriptionoptimizerd",
            "com.apple.ind",
            "com.apple.syncdefaultsd",
        ],
    },
    {
        "id": "apple-account",
        "name": "Apple Account, family and Find My",
        "summary": (
            "Signs in the Apple Account and keeps family members, recovery contacts and shared "
            "locations. A simulator without an account behaves the same without them."
        ),
        "measured_mb": 37,
        "optimized": True,
        "labels": [
            "com.apple.akd",
            "com.apple.appleaccountd",
            "com.apple.appleaccounttransparencyd",
            "com.apple.asktod",
            "com.apple.cdpd",
            "com.apple.familycircled",
            "com.apple.findmy.findmylocated",
            "com.apple.followupd",
        ],
    },
    {
        "id": "links-and-sign-in",
        "name": "Website links and saved sign-ins",
        "summary": (
            "Fetches the files that tie apps to their websites and offers saved passwords and "
            "passkeys. Without them no link file is loaded after an install and passkey requests "
            "fail."
        ),
        "measured_mb": 9,
        "optimized": False,
        "labels": [
            "com.apple.AuthenticationServicesCore.AuthenticationServicesAgent",
            "com.apple.swcd",
        ],
    },
    {
        "id": "push",
        "name": "Push connection",
        "summary": (
            "Holds the connection to Apple's push service. Without it an app gets no device token; "
            "local notifications and simctl push still work."
        ),
        "measured_mb": 7,
        "optimized": False,
        "labels": [
            "com.apple.apsd",
        ],
    },
    {
        "id": "personal-data",
        "name": "Photos, contacts, calendars and reminders",
        "summary": (
            "Serves the photo library, contacts, events and reminders to apps. Without them "
            "requests for contacts, events and reminders fail, the photo picker shows nothing, and "
            "photos and contact cards cannot be imported."
        ),
        "measured_mb": 40,
        "optimized": False,
        "labels": [
            "com.apple.assetsd",
            "com.apple.calaccessd",
            "com.apple.contactsd",
            "com.apple.remindd",
        ],
    },
    {
        "id": "photo-analysis",
        "name": "Photo analysis and iCloud Photos",
        "summary": (
            "Looks for faces, scenes and sensitive content in photos and syncs shared albums. The "
            "library works without them; sensitive content checks report that they are switched "
            "off."
        ),
        "measured_mb": 17,
        "optimized": True,
        "labels": [
            "com.apple.assetsd.nebulad",
            "com.apple.cloudphotod",
            "com.apple.mediaanalysisd",
            "com.apple.mediastream.mstreamd",
            "com.apple.photoanalysisd",
        ],
    },
    {
        "id": "mail-and-messages",
        "name": "Mail and Messages",
        "summary": (
            "Fetches mail, signs in to iMessage and collects what people share. No check in our "
            "test app noticed their absence; a simulator cannot send mail or messages from an app "
            "anyway."
        ),
        "measured_mb": 66,
        "optimized": True,
        "labels": [
            "com.apple.avatarsd",
            "com.apple.businessservicesd",
            "com.apple.cmfsyncagent",
            "com.apple.communicationtrustd",
            "com.apple.dataaccess.dataaccessd",
            "com.apple.email.maild",
            "com.apple.icloudmailagent",
            "com.apple.identityservicesd",
            "com.apple.ids.IDSCredentialsAgent",
            "com.apple.ids_simd",
            "com.apple.idsfoundation.IDSRemoteURLConnectionAgent",
            "com.apple.imautomatichistorydeletionagent",
            "com.apple.imcore.imtransferagent",
            "com.apple.managedassetsd",
            "com.apple.recentsd",
            "com.apple.sociallayerd",
            "com.apple.stickersd",
        ],
    },
    {
        "id": "calls",
        "name": "Phone and FaceTime calls",
        "summary": (
            "Runs calls, also those of apps that use CallKit. Without them CallKit refuses a new "
            "call."
        ),
        "measured_mb": 24,
        "optimized": True,
        "labels": [
            "com.apple.callintelligenced",
            "com.apple.facetimemessagestored",
            "com.apple.telephonyutilities.callservicesd",
        ],
    },
    {
        "id": "apple-apps",
        "name": "Background work of Apple's own apps",
        "summary": (
            "Keeps News, Weather, Music, Books, TV and Maps up to date. Without them MusicKit "
            "reports an unknown error; most other apps notice nothing."
        ),
        "measured_mb": 23,
        "optimized": True,
        "labels": [
            "com.apple.Maps.geocorrectiond",
            "com.apple.Maps.mapspushd",
            "com.apple.Maps.mapssyncd",
            "com.apple.bookdatastored",
            "com.apple.itunescloudd",
            "com.apple.medialibraryd",
            "com.apple.musicd",
            "com.apple.newsd",
            "com.apple.shazamd",
            "com.apple.videosubscriptionsd",
            "com.apple.weatherd",
        ],
    },
    {
        "id": "games",
        "name": "Game Center and game controllers",
        "summary": (
            "Runs Game Center and passes the input of game controllers on. Without an account and "
            "a controller our checks saw no difference."
        ),
        "measured_mb": 17,
        "optimized": True,
        "labels": [
            "com.apple.GameController.gamecontrollerd",
            "com.apple.gamed",
        ],
    },
    {
        "id": "nearby-devices",
        "name": "Apple Watch, CarPlay and nearby devices",
        "summary": (
            "Talks to a paired watch, a car, a TV and accessories. Without them a "
            "WatchConnectivity session never becomes active."
        ),
        "measured_mb": 36,
        "optimized": True,
        "labels": [
            "com.apple.carkitd",
            "com.apple.companiond",
            "com.apple.deviceaccessd",
            "com.apple.nanoprefsyncd.2",
            "com.apple.nanoregistrylaunchd",
            "com.apple.nanotimekitcompaniond",
            "com.apple.photosface",
            "com.apple.rapportd",
            "com.apple.tvremoted",
            "com.apple.wcd",
        ],
    },
    {
        "id": "sharing",
        "name": "Share sheet and AirDrop",
        "summary": (
            "Finds people and devices to share with and fills the share sheet. Without it the "
            "share sheet opens blank."
        ),
        "measured_mb": 12,
        "optimized": False,
        "labels": [
            "com.apple.sharingd",
        ],
    },
    {
        "id": "restrictions",
        "name": "Screen Time and device management",
        "summary": (
            "Applies limits set by parents or by an organisation. Without them Managed Settings "
            "does not keep values and Device Activity cannot be reached."
        ),
        "measured_mb": 50,
        "optimized": True,
        "labels": [
            "com.apple.DeviceConfigurationAgent",
            "com.apple.FamilyControlsAgent",
            "com.apple.ManagedSettingsAgent",
            "com.apple.RemoteManagementAgent",
            "com.apple.ScreenTimeAgent",
            "com.apple.ScreenTimeSettingsAgent",
            "com.apple.UsageTrackingAgent",
            "com.apple.devicemanagementclient.managedappsd",
            "com.apple.devicemanagementclient.mdmd",
            "com.apple.devicesharingd",
            "com.apple.dmd",
            "com.apple.remotemanagementd",
        ],
    },
    {
        "id": "safari-data",
        "name": "Safari sync and password checks",
        "summary": (
            "Syncs bookmarks and tabs and compares saved passwords with known leaks. Safari and "
            "web views still open pages."
        ),
        "measured_mb": 19,
        "optimized": True,
        "labels": [
            "com.apple.Safari.passwordbreachd",
            "com.apple.SafariBookmarksSyncAgent",
            "com.apple.WebBookmarks.webbookmarksd",
        ],
    },
    {
        "id": "files",
        "name": "Files and document providers",
        "summary": (
            "Runs the storage extensions behind the document picker and keeps older versions of "
            "documents. Without them File Provider requests fail and the list of recent documents "
            "is empty."
        ),
        "measured_mb": 11,
        "optimized": False,
        "labels": [
            "com.apple.FileProvider",
            "com.apple.revisiond",
        ],
    },
    {
        "id": "focus-and-clock",
        "name": "Focus, alarms and timers",
        "summary": (
            "Runs Focus modes, alarms and timers. Without them AlarmKit cannot connect; "
            "notifications still appear."
        ),
        "measured_mb": 18,
        "optimized": True,
        "labels": [
            "com.apple.donotdisturbd",
            "com.apple.mobiletimerd",
        ],
    },
    {
        "id": "upkeep",
        "name": "Downloads, experiments and reports of the system",
        "summary": (
            "Downloads system assets and experiment settings and collects statistics and "
            "diagnostics. No check in our test app noticed their absence."
        ),
        "measured_mb": 41,
        "optimized": True,
        "labels": [
            "com.apple.AssetCacheLocatorService",
            "com.apple.diagnosticextensionsd",
            "com.apple.feedbackd",
            "com.apple.geoanalyticsd",
            "com.apple.mobileassetd",
            "com.apple.triald",
        ],
    },
]

FEATURES = [
    {
        "id": "in-app-purchase",
        "name": "In-App Purchase",
        "labels": [
            "com.apple.akd",
            "com.apple.amsaccountsd",
            "com.apple.appstored",
            "com.apple.itunesstored",
            "com.apple.storekitd",
        ],
    },
    {
        "id": "healthkit",
        "name": "HealthKit",
        "labels": [
            "com.apple.healthd",
        ],
    },
    {
        "id": "homekit",
        "name": "HomeKit",
        "labels": [
            "com.apple.homed",
        ],
    },
    {
        "id": "icloud",
        "name": "iCloud and CloudKit",
        "labels": [
            "com.apple.FileProvider",
            "com.apple.akd",
            "com.apple.appleaccountd",
            "com.apple.apsd",
            "com.apple.bird",
            "com.apple.cksharingmanagementd",
            "com.apple.cloudd",
            "com.apple.syncdefaultsd",
        ],
    },
    {
        "id": "contacts",
        "name": "Contacts",
        "labels": [
            "com.apple.contactsd",
        ],
    },
    {
        "id": "calendars",
        "name": "Calendars (EventKit)",
        "labels": [
            "com.apple.calaccessd",
        ],
    },
    {
        "id": "reminders",
        "name": "Reminders (EventKit)",
        "labels": [
            "com.apple.calaccessd",
            "com.apple.remindd",
        ],
    },
    {
        "id": "message-ui",
        "name": "Mail and message composer (MessageUI)",
        "labels": [
            "com.apple.email.maild",
            "com.apple.recentsd",
        ],
    },
    {
        "id": "photos",
        "name": "Photos library and picker",
        "labels": [
            "com.apple.assetsd",
            "com.apple.photoanalysisd",
        ],
    },
    {
        "id": "widgetkit",
        "name": "Widgets and Live Activities",
        "labels": [
            "com.apple.chronod",
            "com.apple.linkd",
            "com.apple.liveactivitiesd",
            "com.apple.navd",
        ],
    },
    {
        "id": "passkit",
        "name": "Wallet and Apple Pay (PassKit)",
        "labels": [
            "com.apple.financed",
            "com.apple.passd",
        ],
    },
    {
        "id": "mapkit",
        "name": "MapKit",
        "labels": [
            "com.apple.geod",
            "com.apple.navd",
        ],
    },
    {
        "id": "weatherkit",
        "name": "WeatherKit",
        "labels": [
            "com.apple.geod",
            "com.apple.weatherd",
        ],
    },
    {
        "id": "game-center",
        "name": "Game Center (GameKit)",
        "labels": [
            "com.apple.gamed",
        ],
    },
    {
        "id": "sirikit",
        "name": "Siri, App Intents and speech recognition",
        "labels": [
            "com.apple.assistant_service",
            "com.apple.assistantd",
            "com.apple.corespeechd",
            "com.apple.linkd",
            "com.apple.mobileassetd",
            "com.apple.siriactionsd",
        ],
    },
    {
        "id": "core-spotlight",
        "name": "Core Spotlight",
        "labels": [
            "com.apple.searchd",
            "com.apple.suggestd",
        ],
    },
    {
        "id": "universal-links",
        "name": "Universal links (associated domains)",
        "labels": [
            "com.apple.swcd",
        ],
    },
    {
        "id": "push-notifications",
        "name": "Push notifications",
        "labels": [
            "com.apple.apsd",
        ],
    },
    {
        "id": "authentication-services",
        "name": "Passwords, passkeys and Sign in with Apple",
        "labels": [
            "com.apple.AuthenticationServicesCore.AuthenticationServicesAgent",
            "com.apple.akd",
            "com.apple.swcd",
        ],
    },
    {
        "id": "family-controls",
        "name": "Family Controls and Screen Time",
        "labels": [
            "com.apple.FamilyControlsAgent",
            "com.apple.ManagedSettingsAgent",
            "com.apple.ScreenTimeAgent",
            "com.apple.UsageTrackingAgent",
            "com.apple.dmd",
        ],
    },
    {
        "id": "app-clips",
        "name": "App Clips",
        "labels": [
            "com.apple.ClipServices.clipserviced",
            "com.apple.swcd",
        ],
    },
    {
        "id": "imessage-apps",
        "name": "iMessage apps and stickers",
        "labels": [
            "com.apple.identityservicesd",
            "com.apple.imcore.imtransferagent",
            "com.apple.stickersd",
        ],
    },
    {
        "id": "accessory-setup",
        "name": "AccessorySetupKit",
        "labels": [
            "com.apple.deviceaccessd",
        ],
    },
    {
        "id": "ad-attribution",
        "name": "Ad attribution (AdAttributionKit, SKAdNetwork)",
        "labels": [
            "com.apple.ap.promotedcontentd",
            "com.apple.storekitd",
        ],
    },
    {
        "id": "alarmkit",
        "name": "AlarmKit",
        "labels": [
            "com.apple.chronod",
            "com.apple.liveactivitiesd",
            "com.apple.mobiletimerd",
            "com.apple.navd",
        ],
    },
    {
        "id": "callkit",
        "name": "CallKit",
        "labels": [
            "com.apple.telephonyutilities.callservicesd",
        ],
    },
    {
        "id": "carplay",
        "name": "CarPlay",
        "labels": [
            "com.apple.carkitd",
        ],
    },
    {
        "id": "document-picker",
        "name": "Document picker and File Provider",
        "labels": [
            "com.apple.FileProvider",
            "com.apple.searchd",
            "com.apple.suggestd",
        ],
    },
    {
        "id": "finance-kit",
        "name": "FinanceKit",
        "labels": [
            "com.apple.financed",
        ],
    },
    {
        "id": "foundation-models",
        "name": "Foundation Models",
        "labels": [
            "com.apple.generativeexperiencesd",
            "com.apple.modelcatalogd",
            "com.apple.modelmanagerd",
        ],
    },
    {
        "id": "game-controller",
        "name": "Game controllers",
        "labels": [
            "com.apple.GameController.gamecontrollerd",
        ],
    },
    {
        "id": "group-activities",
        "name": "SharePlay (GroupActivities)",
        "labels": [
            "com.apple.identityservicesd",
            "com.apple.telephonyutilities.callservicesd",
        ],
    },
    {
        "id": "musickit",
        "name": "MusicKit and the media library",
        "labels": [
            "com.apple.itunescloudd",
            "com.apple.medialibraryd",
        ],
    },
    {
        "id": "sensitive-content",
        "name": "Sensitive content analysis",
        "labels": [
            "com.apple.communicationtrustd",
            "com.apple.mediaanalysisd",
        ],
    },
    {
        "id": "share-sheet",
        "name": "Share sheet",
        "labels": [
            "com.apple.sharingd",
        ],
    },
    {
        "id": "shared-with-you",
        "name": "Shared with You",
        "labels": [
            "com.apple.sociallayerd",
        ],
    },
    {
        "id": "shazamkit",
        "name": "ShazamKit",
        "labels": [
            "com.apple.shazamd",
        ],
    },
    {
        "id": "translation",
        "name": "Translation",
        "labels": [
            "com.apple.mobileassetd",
            "com.apple.translationd",
        ],
    },
    {
        "id": "tv-provider",
        "name": "TV provider sign-in",
        "labels": [
            "com.apple.videosubscriptionsd",
        ],
    },
    {
        "id": "watch-connectivity",
        "name": "Watch Connectivity",
        "labels": [
            "com.apple.nanoregistryd",
            "com.apple.wcd",
        ],
    },
]

PAIRS = [
    {
        "label": "com.apple.ScreenTimeAgent",
        "needs": "com.apple.dmd",
        "effect": "the first one retries without pause and keeps a processor core busy",
    },
    {
        "label": "com.apple.passd",
        "needs": "com.apple.financed",
        "effect": "the first one hangs while it starts, and Wallet calls of an app never return",
    },
    {
        "label": "com.apple.searchd",
        "needs": "com.apple.suggestd",
        "effect": "every notification banner appears about 10 seconds late",
    },
]

PROTECTED = {
    "com.apple.geod": (
        "the navigation service and the map snapshot helper retry without pause and use half a "
        "processor core each, and maps stay empty"
    ),
    "com.apple.managedconfiguration.profiled": (
        "the first boot of a new or erased simulator reports that its data migration failed"
    ),
    "com.apple.nanoregistryd": (
        "simctl bootstatus never reports that the boot is finished"
    ),
    "com.apple.navd": (
        "the Maps app and its widget retry without pause; the open app and the system log together "
        "use more than two processor cores"
    ),
    "com.apple.sleepd": (
        "the Home Screen process and the health services retry without pause and keep the "
        "processor busy"
    ),
    "com.apple.translationd": (
        "Messages and every app that uses the Translation framework retry without pause; the open "
        "app and the system log together use about two processor cores"
    ),
}
