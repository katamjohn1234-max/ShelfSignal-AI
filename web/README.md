# ShelfSignal AI for Vercel

This directory is the Next.js project. The sibling FULL_CODE directory remains the offline training pipeline and Streamlit implementation. The website uses the checked-in snapshot, so Vercel needs no Python runtime, joblib model or organizer pack.

## Run locally

Use Node.js 24 and npm. From the workspace root in PowerShell run

    Set-Location Zenith/web
    npm.cmd ci
    npm.cmd run dev -- --hostname 127.0.0.1

Open http://127.0.0.1:3000. The public replay, investigations, simulator, chain reports and model health work without credentials. Stop the development server with Ctrl+C before building.

## Enable manager operations

1. Create a Neon PostgreSQL project and select Connect. Copy the pooled connection URL including its TLS parameters. Use a dedicated database and a role that owns this app's schema. See [Neon connections](https://neon.com/docs/connect/connect-from-any-app).
2. In Zenith/web run the following once. Skip the copy if you already have .env.local. The second command prints two independent secrets. Save them privately.

       Copy-Item .env.example .env.local
       node -e "for(const k of ['MANAGER_TOKEN','CRON_SECRET'])console.log(k+'='+require('crypto').randomBytes(32).toString('hex'))"

3. Edit .env.local. Set DATABASE_URL to the quoted connection URL and fill MANAGER_TOKEN and CRON_SECRET with the generated values. Never prefix these variables with NEXT_PUBLIC_. Never commit local environment files.
4. Run the following from Zenith/web. The migration creates the shelf schema and can be repeated. The app does not import or alter any previous SQLite records.

       npm.cmd run migrate
       npm.cmd run dev -- --hostname 127.0.0.1

5. Open Manager sign-in and enter only the manager token. It stays in browser memory until sign-out or reload. Anyone with this shared key has write access to all stores. Operator aliases are self-reported. Rotate the key if access changes. Keep the cron secret separate. Use HTTPS for remote access.

Choose a store and audit morning, open a row and save verification. Operational mode uses daily check limits and cooldowns. The official CSV stays immutable. Stock pages use India time independently of the replay date. Thresholds apply per store. Demo batches are opt-in, labeled and excluded from sellable stock. Resolving an alert leaves physical inventory unchanged. Verify removals separately.

## Production checks

    npm.cmd run build
    npm.cmd test
    npm.cmd start -- --hostname 127.0.0.1

Tests require Google Chrome and free local ports 3188 and 55438. They start a temporary in-memory PGlite database, apply the migration, run the production server, test access controls, writes, simulation parity, cron and all eight screens, then shut down. Use a trusted workstation since the temporary test socket is loopback-only and unauthenticated. Tests override database and key settings in child processes.

## Deploy to Vercel

1. Confirm the competition permits publishing the snapshot. All files in public/snapshot, including historical inventory and the prediction CSV, are accessible to visitors. Keep the deployment private if required. Only operational records require the manager key.
2. Commit web including public/snapshot and package-lock.json in the Zenith Git repository. Push to a private Git provider connected to Vercel. Keep .env.local, node_modules and .next excluded.
3. Import the repository in Vercel. Choose **web** as [Root Directory](https://vercel.com/docs/monorepos) for a repository rooted at Zenith. Choose Next.js, Node 24, install command npm ci and build command npm run build. Use the default output directory.
4. Add DATABASE_URL, MANAGER_TOKEN and CRON_SECRET as [server environment variables](https://vercel.com/docs/environment-variables) for Production. Use a separate database and keys for Preview if needed. Run npm.cmd run migrate locally with the production database URL before the first deployment. Deploy and redeploy after changing secrets.
5. Check the deployed URL, sign in, open Expiry Monitor and enable synthetic demo to verify persistence after refreshing and signing back in. The [Vercel cron job](https://vercel.com/docs/cron-jobs/manage-cron-jobs) in vercel.json calls GET /api daily at 01:00 UTC with the cron secret. It updates in-app alerts for initialized stores. External email and SMS are not configured.

## Refresh model data offline

After running the original pipeline, from Zenith/web run

    ..\..\.venv\Scripts\python.exe export.py
    npm.cmd run build
    npm.cmd test

The exporter checks the official top 20 against submission/R1_predictions.csv and copies that CSV byte for byte. It exports the top 60 candidates per store and morning, the chain's official rows, master data and evaluation results. History files contain only candidate pairs and round chart observations to five decimal places. Review and commit the updated snapshot before redeploying.

## Verify a release and publish updates

Run npm.cmd run build and npm.cmd test before pushing. Commit the changed files under web, push the branch to the private repository and verify its preview before promoting to production. If Git integration is disabled, run npx.cmd vercel from the linked web folder for a preview and npx.cmd vercel --prod after verification. Keep the project root consistent with the initial deployment.

For an accessible preview or production URL, run the following from web, substituting the real HTTPS address.

    node smoke.mjs https://your-deployment.vercel.app

The test compares the deployed CSV byte for byte, checks the replay and chart in Chrome and requires an unauthorized API response without credentials. It writes no manager data. A protected preview must first be accessible to the test browser.
