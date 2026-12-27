# QR Studio

## Deploy on Render

1. In Render, choose **New > Blueprint** and connect this GitHub repository.
2. Render reads `render.yaml` and creates the `qr-studio` web service.
3. After the first deploy, open the service's **Environment** page to view the generated `APP_PASSWORD`. Sign in with username `admin` and that password.

The app uses SQLite at `/tmp/users.db` on the free service. Render's free filesystem is temporary, so accounts can be reset when the service restarts or deploys. For persistent accounts, use a paid web service with a persistent disk and set `DB_PATH` to a file under the disk's mount path.

Google sign-in is optional. To enable it, set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI` in the Render service environment, and add the callback URL `/auth/google/callback` under your deployed app's domain in Google OAuth settings.
