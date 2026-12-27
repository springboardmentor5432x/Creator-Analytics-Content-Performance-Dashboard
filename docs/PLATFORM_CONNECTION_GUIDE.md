# Connecting Social Platforms

This guide is for the Creator role. A CreatorIQ user must be signed in as a **Creator** before opening **Connected accounts**. Agency, Marketing Team, and Administrator workspaces cannot connect or view another creator's private social analytics.

## One-time security requirement

Create one stable Fernet key and set it only on the backend:

```env
OAUTH_TOKEN_ENCRYPTION_KEY=<your-fernet-key>
```

Never put a provider client secret, access token, or this encryption key in `frontend/.env`, Vite variables, a commit, or a chat message. Restart the backend after changing `backend/.env`.

## Provider setup matrix

| Platform | Backend variables | Exact local callback URL | Account / provider requirement |
| --- | --- | --- | --- |
| YouTube | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `YOUTUBE_API_KEY` | `http://127.0.0.1:8001/api/integrations/youtube/callback` | Google OAuth app; YouTube Data API v3 and YouTube Analytics API enabled; a channel the selected account can access. |
| Instagram | `META_APP_ID`, `META_APP_SECRET`, `INSTAGRAM_API_CONFIG_ID=28840514288982833`, `INSTAGRAM_LOGIN_TOKEN_TYPE=system_user`, optional `INSTAGRAM_BUSINESS_SYSTEM_USER_ID`, optional `INSTAGRAM_EXPECTED_USERNAME` | `https://parsley-washhouse-tasting.ngrok-free.dev/api/integrations/instagram/callback` | Instagram API with Unified Login; a business portfolio and shared Instagram professional account. The runtime System User ID is resolved from the token's `/me` response; the Business Settings ID is diagnostic only and may differ. When set, the expected username must be the single assigned professional account that is connected. |
| Facebook Pages | `META_OAUTH_CLIENT_ID`, `META_OAUTH_CLIENT_SECRET`; optional `FACEBOOK_OAUTH_CONFIG_ID` | `http://localhost:8001/api/integrations/facebook/callback` | Meta app with Facebook Login for Business configuration using `pages_show_list` and `pages_read_engagement`; the user manages the chosen Page. |
| X | `X_CLIENT_ID`, `X_CLIENT_SECRET` | `http://127.0.0.1:8001/api/integrations/x/callback` | X Developer app using OAuth 2.0 with PKCE; an API plan that grants the requested endpoints. |
| LinkedIn | `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET` | `http://127.0.0.1:8001/api/integrations/linkedin/callback` | LinkedIn app with the member analytics products/scopes approved for that app. |

Instagram and Facebook Pages use separate OAuth configuration IDs and callbacks, while sharing the Meta app credentials. Register each callback URL in its corresponding Meta Login settings.

## Configure and verify one platform

1. Register the provider app in its developer console.
2. Copy the exact callback URL from the table into that provider app. `localhost` and `127.0.0.1` are different values; use the value shown above.
3. Enable the listed API products and request only the scopes the provider has approved for the app.
4. Put the client ID, client secret, and Fernet key in `backend/.env`.
5. Restart the backend. On **Connected accounts**, the provider should change from **Setup required** to **Ready to connect**.
6. Sign in as a Creator, select **Connect _platform_**, complete the provider's consent screen, then return to CreatorIQ.
7. Select **Sync**. Check the last-sync timestamp and any warning shown in the toast. Open Content Analytics, Audience Insights, and Growth & Trends to see only the values that provider returned.

Do this platform by platform. Do not connect a second provider until the first provider's callback and initial sync have completed successfully.

## Platform-specific requirements

### YouTube

- Enable **YouTube Data API v3** and **YouTube Analytics API** in the same Google Cloud project.
- Request `youtube.readonly` and `yt-analytics.readonly`.
- When the Google consent screen is in **Testing**, add every Google account that will connect as a test user. Otherwise Google returns `403: access_denied` before CreatorIQ can receive the callback.
- The initial sync stores cumulative video totals as a baseline. It does not label that lifetime counter as a 7/30/90-day value. Sync on a later date to record a real delta if video-level daily Analytics data is unavailable.

### Instagram

- Uses the Facebook Login for Business dialog at `https://www.facebook.com/{META_GRAPH_API_VERSION}/dialog/oauth` with `META_APP_ID`, `config_id`, `response_type=code`, `override_default_response_type=true`, and secure OAuth state. No explicit `scope` parameter is sent.
- Use the Instagram Unified Login configuration `28840514288982833` with a **System-user access token (SUAT)** and the **Never** expiration policy. `INSTAGRAM_API_CONFIG_ID` must not point at the older User-token configuration `1156881000165967`; set `INSTAGRAM_LOGIN_TOKEN_TYPE=system_user`.
- Exchange the authorization code once at `graph.facebook.com/{version}/oauth/access_token`. The token is validated with Meta's `debug_token` response for validity, app ID, actual token type, granted `instagram_basic` permission, and `expires_at`. A token is stored without an expiration only when Meta returns explicit `expires_at=0` for this selected Never-expiring configuration.
- Discover assets through `/{system-user-id}/assigned_instagram_accounts` using the API-visible System User ID returned by `/me?fields=id`; this is not the Business Portfolio ID and not the `/me/assigned_instagram_accounts` edge. Each returned Instagram account ID and its `permitted_roles` are stored with encrypted token metadata. A linked Facebook Page, Catalog, `catalog_management`, or `pages_show_list` is not required by CreatorIQ.
- The `config_id` selects a Meta-hosted Login for Business configuration. The authorization URL does not select asset types; Meta’s configuration must request Instagram accounts rather than Product Catalogs. No `catalog_management` permission is requested by CreatorIQ.
- Profile, media, and Insights calls use `graph.facebook.com/{version}/{instagram_account_id}`. `instagram_manage_insights`, `instagram_manage_comments`, and `instagram_content_publish` are used only when the corresponding permission is actually granted in the selected Meta configuration.
- Comment listing and replies require `instagram_manage_comments`. Photo publishing uses the `/media` container and `/media_publish` endpoints and requires `instagram_content_publish`; the image must be a publicly reachable HTTPS JPEG. Video, Reel, Story, and carousel publishing are not exposed by the current CreatorIQ endpoint.
- The redirect URL must exactly match the supplied ngrok callback in both the Meta configuration and CreatorIQ environment.
- A token alone does not guarantee every Insight field. The dashboard will leave unsupported fields unavailable.

### Facebook Pages

- Create a **Facebook Login for Business** configuration in the Meta app and copy its configuration ID into `FACEBOOK_OAUTH_CONFIG_ID`.
- The Facebook user authorising the connection must manage the Page.
- Include only `pages_show_list` and `pages_read_engagement` in the configuration. Do not request `read_insights` or `pages_read_user_content`; Meta now treats them as invalid scopes for many apps, and `pages_read_engagement` covers Page post and Insights access.
- When a `FACEBOOK_OAUTH_CONFIG_ID` is set, that Login configuration controls the granted permissions; the OAuth request does not also send an explicit `scope` parameter. After consent, the callback checks `/me/permissions` and `/me/accounts`, and distinguishes a missing `pages_show_list` grant from an empty Page list or a Graph API error.
- Do not add `business_management` solely because `/me/accounts` is empty. First verify the actual grant statuses and the Page assignments visible to the authorizing personal account.
- During development, use an app Admin/Developer/Tester account; advanced access may be required for accounts outside those roles.
- The connector handles Pages, not private personal-profile analytics. It imports all Pages the authorized person can manage.

### X

- Enable OAuth 2.0 authorization-code flow with PKCE and refresh-token access.
- Request `users.read`, `tweet.read`, and `offline.access`.
- X API plans control endpoint availability and usage limits. A successful login does not create access to an endpoint excluded by the plan.

### LinkedIn

- Register an app and obtain approval for the member analytics products before requesting analytics scopes.
- The default configuration requests `openid`, `profile`, `email`, `r_member_postAnalytics`, `r_member_profileAnalytics`, and `r_member_social`; request only scopes the app is approved to use.
- Member post and follower analytics can remain unavailable even after a successful OAuth sign-in if LinkedIn has not granted product access.

## What a successful first sync means

A successful first sync proves that CreatorIQ could obtain and securely store an approved connection and import the data exposed at that moment. It does **not** guarantee demographics, reach, impressions, watch time, or historical daily trends. Provider eligibility, scopes, thresholds, API plans, and reporting delays determine those fields.

The UI must show unavailable metrics as unavailable; it must not replace them with sample data or zero-value claims.
