# Plan: Role-Based Landing Pages (simplified demo version)

Status: **proposal, awaiting approval.** No code has been changed. This replaces the earlier, larger plan.

## Goal

Three simple landing pages, one shared Buddy assistant.

| Role | After login | Page content |
|---|---|---|
| EMPLOYEE | `/employee/home` | Welcome, progress, checklist, upcoming meetings, link to Buddy |
| HR | `/hr` | Onboarding progress table, link to Buddy |
| IT | `/it` | Simple welcome page, link to Buddy |

`/chat` stays open to every signed-in user. Nothing changes in the RAG pipeline, chat service, document access control or backend authentication.

## What already exists and is reused as is

| Existing piece | Used for |
|---|---|
| `AuthProvider` / `useAuth` ([frontend/src/hooks/useAuth.tsx](../frontend/src/hooks/useAuth.tsx)) | Holds `user.role`. Reloaded from `/api/auth/me` on refresh, so a refresh keeps the session. |
| `RequireAuth` (inside [frontend/src/App.tsx](../frontend/src/App.tsx)) | Sends signed-out users to `/login` and waits while loading. Unchanged. |
| `AppLayout` (header, role badge, sign out) | Wraps every signed-in page, including the new ones. |
| `api.get` in [frontend/src/services/api.ts](../frontend/src/services/api.ts) | Calls the two existing endpoints (cookie included). |
| `GET /api/employee/dashboard` (Employee only) | Employee page data. |
| `GET /api/hr/onboarding` (HR only) | HR page data. |
| Backend `require_roles` and the chat API's plain `get_current_user` | The real security boundary. HR and IT get 403 on the employee API, and Employee and IT get 403 on the HR API. Chat is open to all roles, already tested for all three. |
| `ChatPage` and the whole chat stack | Untouched. |

## Backend

**No changes.** Login and `/me` already return `role`, the two data endpoints exist and are role-protected, and `/api/chat` already accepts every signed-in role. There is no IT endpoint, and none is added.

## Files to modify (4)

| File | Change | Why |
|---|---|---|
| [frontend/src/types/index.ts](../frontend/src/types/index.ts) | Add one constant next to the existing `Role` type: `ROLE_HOME = { EMPLOYEE: '/employee/home', HR: '/hr', IT: '/it' }`. | The role-to-page mapping is needed in the login page, the router and the nav. One small constant is simpler than a utility file. It cannot live in `App.tsx`, which would create a circular import with `LoginPage`. |
| [frontend/src/hooks/useAuth.tsx](../frontend/src/hooks/useAuth.tsx) | `login` returns the user it already receives from the server (about 2 lines). | `LoginPage` needs the role the moment login succeeds. Its own `user` value is still stale at that point. |
| [frontend/src/pages/LoginPage.tsx](../frontend/src/pages/LoginPage.tsx) | Replace the two hard-coded `/chat` redirects (lines 14 and 22) with `ROLE_HOME[role]`. | This is the entire login-redirect change. |
| [frontend/src/App.tsx](../frontend/src/App.tsx) | (a) Add three routes inside the existing guarded layout, each wrapped in a small inline `RequireRole`. (b) Add a tiny inline `GoHome` redirect. (c) Make the catch-all (`*`, which also covers `/`) go to the user's home instead of `/chat`. | Role protection and the new pages. `RequireRole` is about 4 lines: if `user.role` is not the required one, redirect to the user's own home. It sits next to `RequireAuth`, which stays as is. |
| [frontend/src/layouts/AppLayout.tsx](../frontend/src/layouts/AppLayout.tsx) | Add a "Home" link to `ROLE_HOME[user.role]` beside the existing "Assistant" link. | Without it, someone in chat has no way back to their landing page. |

**Test file to update (1):** [frontend/src/pages/LoginPage.test.tsx](../frontend/src/pages/LoginPage.test.tsx). Its tests assume `/chat` and use a user with no role. It needs the mocked `login` to return a user with a role, plus routes for the three landing pages.

## Files to create (5)

| File | Content |
|---|---|
| `frontend/src/pages/EmployeeHomePage.tsx` | Fetches `/api/employee/dashboard` with `api.get` in a `useEffect`. Shows the welcome line, a progress bar (done of total), the checklist (title, owner department, done tick), upcoming meetings (title, person, time), and a "Chat with Nexora Buddy" `<Link to="/chat">`. Simple loading and error text. The response type is declared inside this file. |
| `frontend/src/pages/HrPortalPage.tsx` | Fetches `/api/hr/onboarding`. Shows a table: name, department, job title, join date, progress. Plus the Buddy link. Same loading and error handling. |
| `frontend/src/pages/ItPortalPage.tsx` | No data fetching. Welcome message with the user's name and job title, a short line about what Buddy can help with, and the Buddy link. |
| `frontend/src/App.test.tsx` | Routing tests (see below). |
| `frontend/src/pages/PortalPages.test.tsx` | The employee and HR pages render their data and show an error message when the call fails. |

Each page wraps its content in its own scrolling container (`h-full overflow-y-auto`), because `AppLayout`'s main area has a fixed height. This needs no layout change.

## Deliberately left out

- No new hooks, services, utility files, route-guard files or shared components.
- No deep-link restoration. A signed-out visit to `/hr` goes to `/login` and, after login, to the user's home.
- No central 401 handling. If a session expires while a portal page is open, that page shows its error message, and the next navigation or refresh goes to the login page. The chat page keeps its existing 401 handling.
- No new libraries, no new backend code, no IT data.
- The employee page does not show pending or resolved requests, which the endpoint also returns.

## Behaviour

- **Login:** the role from the server response picks the page, using `replace` so the back button does not return to the login form.
- **Opening `/login` while signed in:** redirects to the user's home.
- **Opening another role's page** (for example an employee typing `/hr`): redirected to their own home. The data call would return 403 anyway.
- **Opening `/` or an unknown path:** goes to the user's home.
- **`/chat`:** available to all three roles, directly or through the links.
- **Refresh:** `/me` restores the user and the guards wait for it, so the user stays on the same page.
- **Security:** the redirect role comes only from the server. The route guards are navigation convenience, and the server enforces access (403 on the data APIs, and the unchanged per-role document filtering in chat).

## Tests

**New `App.test.tsx`** (mocks `useAuth`, the chat page and the data calls):
- Each of EMPLOYEE, HR and IT can open `/chat`.
- Each role opens its own landing page.
- Each role opening the other two landing pages ends up on its own page.
- `/` and an unknown path go to the user's home.
- Signed out goes to `/login`.

**Updated `LoginPage.test.tsx`:**
- Login as each role ends on the right page.
- A failed login stays on the form.
- Already signed in at `/login` goes to the role home.

**Existing tests that must keep passing:** all 29 frontend tests (apart from the updated login ones) and all backend tests, unchanged. Backend coverage that already exists: login returns the role, 403s on the employee and HR endpoints, all three roles can chat, and role-based document filtering.

**Manual check:** sign in as `priya.nair`, `sneha.kapoor` and `vikram.singh`. Confirm each landing page, open Buddy from each, and as the employee ask an HR-only question to confirm it is still declined.

## Order of work

1. Add `ROLE_HOME`, make `login` return the user, change `LoginPage`, update its tests.
2. Add the three pages. IT first (static), then Employee, then HR.
3. Add the routes, `RequireRole`, `GoHome` and the "Home" nav link in `App.tsx` and `AppLayout.tsx`.
4. Write `App.test.tsx` and `PortalPages.test.tsx`.
5. Run typecheck, build and the tests, then the manual three-account check. Add a short note to the README.

Size estimate: 4 small edits, 5 new files, all frontend only.
