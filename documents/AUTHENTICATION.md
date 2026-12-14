# Authentication System Documentation

## Overview

HoppyBrew now has a complete JWT-based authentication and authorization system implemented and tested.

## Features

### 1. User Management
- User registration with email validation
- Secure password storage using bcrypt hashing
- User profiles with first name, last name, and username
- User activation/deactivation (is_active flag)
- Email verification support (is_verified flag)

### 2. Role-Based Access Control (RBAC)

Three user roles are supported:
- **viewer**: Read-only. Can read the brewing data (recipes, batches, ingredients and inventory,
  styles, profiles, fermentation readings, the dashboard) and change none of it. Cannot read
  devices, app or notification settings, the supplier/purchasing side or other users (#309)
- **brewer**: Can create and manage recipes, batches, and brewing data
- **admin**: Full system access, can manage users and system configuration

Role hierarchy: admin > brewer > viewer

### 3. Authentication Flow

#### Registration
```bash
POST /auth/register
Content-Type: application/json

{
  "username": "johndoe",
  "email": "john@example.com",
  "password": "securepassword123",
  "first_name": "John",
  "last_name": "Doe",
  "role": "brewer"
}
```

#### Login
```bash
POST /auth/token
Content-Type: application/x-www-form-urlencoded

username=johndoe&password=securepassword123
```

Response:
```json
{
  "access_token": "<the JWT access token>",
  "token_type": "bearer"
}
```

#### Accessing Protected Endpoints
Scripts, devices and other API clients include the JWT token in the
Authorization header:
```bash
GET /auth/me
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

#### The browser app: a session cookie (#614)
The web app never holds the token in JavaScript. Its sign-in sends the
`X-HoppyBrew-CSRF` header, and for such a request `POST /auth/token` also sets
the token as a cookie:

```
Set-Cookie: hoppybrew_session=<jwt>; HttpOnly; Max-Age=604800; Path=/; SameSite=lax; Secure
```

- **HttpOnly**: no script in the page can read it, so an injected script
  cannot take the session elsewhere.
- **Max-Age**: the token's own lifetime (`ACCESS_TOKEN_EXPIRE_MINUTES`). A
  persistent cookie, so an installed PWA stays signed in when the phone
  closes it; it never outlives the token inside it.
- **Secure**: `AUTH_COOKIE_SECURE=auto` (default) sets it when the sign-in page
  was https and leaves it off for a plain-http one (the LAN port, `nuxt dev`),
  because a browser does not store a Secure cookie for a plain-http page.
  `true` / `false` force it.
- **SameSite=Lax, Path=/**, no Domain: sent only to this host.

The API accepts the cookie wherever it accepts the bearer header; if a request
carries both, the header is used. A request that is authenticated by the cookie
and is not a read (anything but GET, HEAD, OPTIONS) must also carry the
`X-HoppyBrew-CSRF` header, or it is refused with 403. A form on another site
can make the browser send the cookie but cannot add a header, and a
cross-origin `fetch` that adds one needs a CORS preflight that only
`CORS_ORIGINS` passes (`*` is refused at startup while credentials are on).
`X-Requested-With` is deliberately not used: Cloudflare Access answers it with a
401, which the app would read as "signed out".

`POST /auth/logout` (with the same header) removes the cookie. It does not
revoke the token: there is no revocation list, and nothing in the browser can
read the token any more.

### 4. Protected Endpoints

#### Public Endpoints
- POST /auth/token - Login
- POST /auth/logout - Remove the browser's session cookie

#### User Endpoints (Requires Authentication)
- GET /auth/me - Get current user information
- GET /users/{id} - Get user by ID
- PUT /users/{id} - Update user (own profile or admin)
- DELETE /users/{id} - Delete user (admin only)

#### Admin Endpoints (Requires Admin Role)
- GET /users - List all users (the old `GET /users/` still answers for one release, deprecated)

## Security Features

### Password Security
- Passwords are hashed using bcrypt with automatic salting
- Plain passwords are never stored in the database
- Minimum password length enforcement recommended (implement in frontend)

### JWT Token Security
- Tokens expire after 7 days (10080 minutes; configurable via ACCESS_TOKEN_EXPIRE_MINUTES). There is no refresh token: when it expires, the user signs in again
- Tokens are signed using HS256 algorithm
- Secret key is configurable via environment variables
- Token payload includes username and expiration time

### Environment Configuration
All security-sensitive settings are configurable via environment variables:

```bash
# Required in production
SECRET_KEY=your-secret-key-at-least-32-characters-long
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=10080

# Database configuration
DATABASE_URL=postgresql://user:pass@localhost:5432/hoppybrew_db

# CORS configuration
CORS_ORIGINS=http://localhost:3000,https://yourdomain.com
```

## Database Schema

The `user` table includes:
- `id` (Primary Key)
- `username` (Unique, Indexed)
- `email` (Unique, Indexed)
- `password` (Deprecated, for backwards compatibility)
- `hashed_password` (Bcrypt hash)
- `first_name`
- `last_name`
- `role` (Enum: admin, brewer, viewer)
- `is_active` (Boolean)
- `is_verified` (Boolean)
- `created_at` (Timestamp)
- `updated_at` (Timestamp)

## Migration

The user authentication system is created by migration 0007:
```bash
# Run migrations to create the user table
cd /home/runner/work/HoppyBrew/HoppyBrew
TESTING=1 alembic upgrade head
```

## Testing

All authentication functionality is tested:
- User registration
- User login with JWT token generation
- Protected endpoint access control
- Role-based authorization
- Invalid credentials handling

Run tests:
```bash
cd services/backend
TESTING=1 pytest tests/test_auth.py -v
```

Current test results: **5/5 tests passing** ✅

## Usage Examples

### Python Client Example
```python
import requests

# Register a new user
response = requests.post('http://localhost:8000/api/auth/register', json={
    'username': 'brewer1',
    'email': 'brewer1@example.com',
    'password': 'securepass123',
    'role': 'brewer'
})
print(f"User created: {response.json()}")

# Login
response = requests.post('http://localhost:8000/api/auth/token', data={
    'username': 'brewer1',
    'password': 'securepass123'
})
token = response.json()['access_token']

# Access protected endpoint
headers = {'Authorization': f'Bearer {token}'}
response = requests.get('http://localhost:8000/api/auth/me', headers=headers)
print(f"Current user: {response.json()}")
```

### JavaScript/TypeScript Example
```typescript
// Login
const loginResponse = await fetch('http://localhost:8000/api/auth/token', {
  method: 'POST',
  headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  body: new URLSearchParams({
    username: 'brewer1',
    password: 'securepass123'
  })
});
const { access_token } = await loginResponse.json();

// Access protected endpoint
const userResponse = await fetch('http://localhost:8000/api/auth/me', {
  headers: { 'Authorization': `Bearer ${access_token}` }
});
const user = await userResponse.json();
console.log('Current user:', user);
```

## Production Deployment

### Required Steps

1. **Set SECRET_KEY**
   ```bash
   # Generate a secure random key
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   # Add to .env file
   SECRET_KEY=<generated-key>
   ```

2. **Configure Database**
   ```bash
   DATABASE_URL=postgresql://user:password@host:5432/database
   ```

3. **Run Migrations**
   ```bash
   alembic upgrade head
   ```

4. **Create Admin User**
   ```python
   from auth import get_password_hash
   from Database.Models.users import Users, UserRole
   from database import SessionLocal
   
   db = SessionLocal()
   admin = Users(
       username='admin',
       email='admin@yourdomain.com',
       hashed_password=get_password_hash('your-admin-password'),
       role=UserRole.admin,
       is_active=True,
       is_verified=True
   )
   db.add(admin)
   db.commit()
   ```

5. **Enable HTTPS**
   - Use a reverse proxy (nginx, Apache) with SSL/TLS
   - Set SSL_REDIRECT=true in production

## Security Considerations

### Implemented
✅ Password hashing with bcrypt
✅ JWT token-based authentication
✅ Role-based access control
✅ Environment-based configuration
✅ Token expiration
✅ Secure password storage (never plain text)
✅ SQL injection protection (SQLAlchemy ORM)
✅ CORS configuration

### Recommended Enhancements
- Rate limiting on login endpoint
- Password complexity requirements
- Account lockout after failed attempts
- Two-factor authentication (2FA)
- Password reset via email
- Refresh tokens for long-lived sessions
- Audit logging for authentication events

## Troubleshooting

### Common Issues

**Issue**: "Could not validate credentials" error
- **Solution**: Check if token is expired or SECRET_KEY has changed

**Issue**: "Not enough permissions" error  
- **Solution**: User role doesn't have access to endpoint. Check role requirements.

**Issue**: "SECRET_KEY must be at least 32 characters"
- **Solution**: Generate a proper SECRET_KEY as shown in production deployment section

**Issue**: Tests failing with "no such table: user"
- **Solution**: Ensure Users model is imported in Database/Models/__init__.py
- **Solution**: Check that conftest.py uses StaticPool for SQLite :memory: databases

## Further Reading

- [FastAPI Security Documentation](https://fastapi.tiangolo.com/tutorial/security/)
- [JWT.io](https://jwt.io/) - JWT token debugger
- [Passlib Documentation](https://passlib.readthedocs.io/)
- [OAuth2 Password Flow](https://oauth.net/2/grant-types/password/)
