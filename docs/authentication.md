# Authentication

Nothing is visible without a complete login: **username + password**, then a **6-digit code**
of an authenticator app (Google / Microsoft Authenticator). One login is valid for all sections.

## How it works

| File in `src/auth/` | Job |
|---|---|
| `passwords.py` | bcrypt hashes (passwords of 12 characters or more, up to 72 bytes) |
| `otp.py` | one-time codes (TOTP) and QR code |
| `store.py` | `data/users.db`: the only SQL of the authentication |
| `service.py` | the rules: errors, lock, sessions |
| `web.py` | login pages (Flask) and protection of the application |
| `commands.py` | user commands of `manage.py` |

- `create_app()` calls `init_auth(app.server)`: one check runs before **every** request. Without a
  session, pages go to `/login` and Dash callbacks answer 401. Only the login pages, the style and
  the logo are public.
- **Lock:** 5 errors (passwords and codes together) lock the user for 15 minutes. The errors are
  reset only by a complete login. The message is the same for an unknown user, a wrong password
  and a locked user.
- **Code:** valid for 30 seconds (one code before and after is accepted) and only once. After the
  password there are 5 minutes to type it.
- **Session:** 8 hours. The cookie is signed, HttpOnly and SameSite=Lax and contains a random
  token; the database stores only its hash. Logout deletes the session on the server, so a copy
  of the cookie stops working. Forms have a CSRF token.
- **Roles:** `user` and `admin` (`@require_role("admin")`). No page needs `admin` yet.
- `users.db` is separate from `platform.db`: a login never changes the market database.

## Users

```
python manage.py create-user --username NAME                # add --role admin for an admin
python manage.py reset-otp   --username NAME                # lost phone: new QR code
python manage.py unlock      --username NAME                # end the lock before 15 minutes
python manage.py create-demo                                # demo user, same on every PC
```

`create-user` asks the password twice (hidden) and saves the QR code in `data/qr_NAME.png`: scan
it, then delete it. `create-demo` uses `DEMO_PASSWORD` and `DEMO_OTP_SECRET` of `.env`; if they are
missing it creates them there. To have the same demo user on another PC, copy the two lines
privately into its `.env`.

## Settings (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `AUTH_ENABLED` | `true` | only `false` switches the login off; ignored in the executable |
| `SECRET_KEY` | file `data/secret.key` | signs the cookies; shorter than 32 characters = ignored |
| `COOKIE_SECURE` | `false` | set `true` when the site uses HTTPS |
| `APP_DEBUG` | `false` | `true` = automatic reload, for development only |

> **`AUTH_ENABLED=false` is for development only. Remove it before the demo and the delivery.**

Never on git: `.env`, `data/users.db`, `data/secret.key`, `data/*.png`.

## Limits

- The OTP secrets are in clear text in `users.db`: the server needs them to compute the codes.
  Protect that file.
- `reset-otp` does not unlock a locked user: use `unlock`.
- The clock of the PC must be right, otherwise the codes are refused.
- The login protects the interface. In the executable the database files stay readable on the disk.
- Whoever knows a username can lock it for 15 minutes with wrong attempts.
- The demo user is shared: two people cannot use the same code, and the lock is for both.
- No recovery codes, no password change or user deletion command yet.
- Online it needs HTTPS (`COOKIE_SECURE=true`) and a production server instead of `app.run`.
