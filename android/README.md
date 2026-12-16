# BetBlits Android app

A small Android app (Trusted Web Activity) that opens https://betblits.com full
screen in Chrome, with BetBlits' icon and name, and shows the site's push
notifications (wins, deposits, withdrawals, support replies) as app notifications.

The built app is served at https://betblits.com/app/betblits.apk
(`apps/web/public/app/betblits.apk`). `apps/web/public/.well-known/assetlinks.json`
proves to Android that the app and the site belong together; without it the app
shows a browser address bar.

## Signing key (keep it safe, never commit it)

Updates must be signed with the SAME key, or phones refuse to install them.
`keystore.properties` and the `.jks` file are ignored by git because this repo
is public. Keep both somewhere safe and private.

`keystore.properties` looks like:

    storeFile=/full/path/to/betblits-release.jks
    storePassword=...
    keyAlias=betblits
    keyPassword=...

## Building a new version

1. Raise `versionCode` (and `versionName`) in `app/build.gradle`.
2. Put `keystore.properties` in this folder and `sdk.dir=/path/to/android/sdk`
   in `local.properties`.
3. Run `gradle assembleRelease` (Gradle 8.14, Java 17+).
4. Copy `app/build/outputs/apk/release/app-release.apk` to
   `apps/web/public/app/betblits.apk`.
