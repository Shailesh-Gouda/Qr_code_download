from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
import os
import sqlite3
import secrets
import time
import json
import uuid
from urllib.parse import quote_plus
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

import qrcode
from PIL import Image, ImageColor
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 4 * 1024 * 1024  # 4MB upload limit
ALLOWED_LOGO_EXT = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-me')
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

APP_USERNAME = os.environ.get('APP_USERNAME', 'admin')
APP_PASSWORD_HASH = generate_password_hash(os.environ.get('APP_PASSWORD', 'admin123'))
DB_PATH = os.environ.get('DB_PATH', os.path.join(os.path.dirname(__file__), 'users.db'))

GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '').strip()
GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET', '').strip()
GOOGLE_REDIRECT_URI = os.environ.get('GOOGLE_REDIRECT_URI', '').strip()


try:
    RESAMPLE = Image.Resampling.LANCZOS
except AttributeError:
    RESAMPLE = Image.LANCZOS


ERROR_MAP = {
    'L': qrcode.constants.ERROR_CORRECT_L,
    'M': qrcode.constants.ERROR_CORRECT_M,
    'Q': qrcode.constants.ERROR_CORRECT_Q,
    'H': qrcode.constants.ERROR_CORRECT_H,
}


def allowed_logo(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_LOGO_EXT


def clamp_int(value, default, min_value, max_value):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(min_value, min(max_value, parsed))


def parse_color(value, fallback):
    try:
        ImageColor.getrgb(value)
        return value
    except Exception:
        return fallback


def detect_nav_logo():
    for ext in ('png', 'jpg', 'jpeg', 'gif', 'svg', 'webp'):
        candidate = os.path.join(app.static_folder, f'logo.{ext}')
        if os.path.exists(candidate):
            return f'logo.{ext}'
    return None


def normalize_handle(raw):
    return (raw or '').strip().replace(' ', '')


def digits_only(value):
    return ''.join(ch for ch in (value or '') if ch.isdigit())


def validate_max_digits(label, value, max_digits):
    digits = digits_only(value)
    if not digits:
        return '', None
    if len(digits) > max_digits:
        return '', f'{label} must be at most {max_digits} digits.'
    return digits, None


def build_social_payload(platform, handle, whatsapp_country, whatsapp_message):
    name = (platform or '').strip().lower()
    user = normalize_handle(handle)

    if name == 'facebook' and user:
        return f'https://www.facebook.com/{user.lstrip("@")}'
    if name == 'instagram' and user:
        return f'https://www.instagram.com/{user.lstrip("@")}'
    if name == 'youtube' and user:
        return f'https://www.youtube.com/{user}'
    if name == 'x' and user:
        return f'https://x.com/{user.lstrip("@")}'
    if name == 'linkedin' and user:
        return f'https://www.linkedin.com/in/{user.lstrip("@")}'
    if name == 'telegram' and user:
        return f'https://t.me/{user.lstrip("@")}'
    if name == 'tiktok' and user:
        if user.startswith('@'):
            return f'https://www.tiktok.com/{user}'
        return f'https://www.tiktok.com/@{user}'
    if name == 'website' and user:
        if user.startswith('http://') or user.startswith('https://'):
            return user
        return f'https://{user}'
    if name == 'whatsapp':
        country, country_err = validate_max_digits('Country code', whatsapp_country, 4)
        if country_err:
            flash(country_err)
            return ''

        number, number_err = validate_max_digits('WhatsApp number', user, 10)
        if number_err:
            flash(number_err)
            return ''

        if country and number and not number.startswith(country):
            number = country + number
        if not number:
            return ''
        message = quote_plus((whatsapp_message or '').strip())
        if message:
            return f'https://wa.me/{number}?text={message}'
        return f'https://wa.me/{number}'

    return ''


def dt_local_to_ics(value):
    raw = (value or '').strip()
    if not raw:
        return ''
    cleaned = raw.replace('-', '').replace(':', '')
    if len(cleaned) == 13 and 'T' in cleaned:
        return f'{cleaned}00'
    if len(cleaned) == 15 and 'T' in cleaned:
        return cleaned
    return ''


def build_payload_from_form(form):
    mode = (form.get('mode') or '').strip().lower()

    if mode == 'social':
        return build_social_payload(
            form.get('social_platform'),
            form.get('social_handle'),
            form.get('whatsapp_country'),
            form.get('whatsapp_message'),
        )

    if mode == 'email':
        email_to = (form.get('email_to') or '').strip()
        email_subject = quote_plus((form.get('email_subject') or '').strip())
        email_body = quote_plus((form.get('email_body') or '').strip())
        if not email_to:
            return ''
        query = []
        if email_subject:
            query.append(f'subject={email_subject}')
        if email_body:
            query.append(f'body={email_body}')
        return f'mailto:{email_to}' + (f'?{"&".join(query)}' if query else '')

    if mode == 'phone':
        number, err = validate_max_digits('Phone number', form.get('phone_number'), 10)
        if err:
            flash(err)
            return ''
        return f'tel:{number}' if number else ''

    if mode == 'sms':
        number, err = validate_max_digits('SMS number', form.get('sms_number'), 10)
        if err:
            flash(err)
            return ''
        body = quote_plus((form.get('sms_message') or '').strip())
        if not number:
            return ''
        return f'sms:{number}' + (f'?body={body}' if body else '')

    if mode == 'wifi':
        ssid = (form.get('wifi_ssid') or '').replace(';', '')
        password = (form.get('wifi_password') or '').replace(';', '')
        security = (form.get('wifi_security') or 'WPA').upper()
        hidden = 'true' if form.get('wifi_hidden') == 'on' else 'false'
        if not ssid:
            return ''
        return f'WIFI:T:{security};S:{ssid};P:{password};H:{hidden};;'

    if mode == 'location':
        lat = (form.get('location_lat') or '').strip()
        lon = (form.get('location_lon') or '').strip()
        if not lat or not lon:
            return ''
        return f'geo:{lat},{lon}'

    if mode == 'vcard':
        full_name = (form.get('vcard_name') or '').strip()
        org = (form.get('vcard_org') or '').strip()
        title = (form.get('vcard_title') or '').strip()
        phone, err = validate_max_digits('vCard phone', form.get('vcard_phone'), 10)
        if err:
            flash(err)
            return ''
        email = (form.get('vcard_email') or '').strip()
        website = (form.get('vcard_website') or '').strip()
        address = (form.get('vcard_address') or '').strip()
        if not full_name:
            return ''
        lines = [
            'BEGIN:VCARD',
            'VERSION:3.0',
            f'FN:{full_name}',
        ]
        if org:
            lines.append(f'ORG:{org}')
        if title:
            lines.append(f'TITLE:{title}')
        if phone:
            lines.append(f'TEL;TYPE=CELL:{phone}')
        if email:
            lines.append(f'EMAIL:{email}')
        if website:
            lines.append(f'URL:{website}')
        if address:
            lines.append(f'ADR:;;{address};;;;')
        lines.append('END:VCARD')
        return '\n'.join(lines)

    if mode == 'event':
        summary = (form.get('event_title') or '').strip()
        place = (form.get('event_location') or '').strip()
        description = (form.get('event_description') or '').strip()
        start_raw = dt_local_to_ics(form.get('event_start'))
        end_raw = dt_local_to_ics(form.get('event_end'))
        if not summary or not start_raw:
            return ''
        lines = [
            'BEGIN:VCALENDAR',
            'VERSION:2.0',
            'BEGIN:VEVENT',
            f'SUMMARY:{summary}',
            f'DTSTART:{start_raw}',
        ]
        if end_raw:
            lines.append(f'DTEND:{end_raw}')
        if place:
            lines.append(f'LOCATION:{place}')
        if description:
            lines.append(f'DESCRIPTION:{description}')
        lines.extend(['END:VEVENT', 'END:VCALENDAR'])
        return '\n'.join(lines)

    return ''


def make_qr_image(data, fill_color, back_color, error_level, box_size, border, transparent_bg):
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_MAP.get(error_level, qrcode.constants.ERROR_CORRECT_M),
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill_color=fill_color, back_color=back_color).convert('RGBA')

    if transparent_bg:
        target_bg = ImageColor.getrgb(back_color)
        pixels = img.getdata()
        updated = []
        for px in pixels:
            if px[:3] == target_bg:
                updated.append((px[0], px[1], px[2], 0))
            else:
                updated.append(px)
        img.putdata(updated)

    return img


def apply_logo(qr_img, logo_path, logo_scale):
    with Image.open(logo_path).convert('RGBA') as logo:
        qr_w, qr_h = qr_img.size
        max_dim = int(min(qr_w, qr_h) * logo_scale)
        max_dim = max(30, max_dim)
        logo.thumbnail((max_dim, max_dim), RESAMPLE)

        pad = max(6, max_dim // 12)
        badge = Image.new('RGBA', (logo.width + (pad * 2), logo.height + (pad * 2)), (255, 255, 255, 235))
        badge.paste(logo, (pad, pad), logo)

        pos = ((qr_w - badge.width) // 2, (qr_h - badge.height) // 2)
    qr_img.paste(badge, pos, badge)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                email TEXT UNIQUE,
                password_hash TEXT,
                provider TEXT NOT NULL DEFAULT 'local',
                google_sub TEXT UNIQUE,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


init_db()


@app.get('/healthz')
def health_check():
    return {'status': 'ok'}, 200


def is_logged_in():
    return bool(session.get('user'))


def safe_redirect_target(value):
    raw = (value or '').strip()
    if not raw:
        return ''
    if raw.startswith('/'):
        return raw
    return ''


def now_ts():
    return int(time.time())


def set_session_user(user_row):
    def row_value(row, key):
        try:
            return row[key]
        except Exception:
            try:
                return getattr(row, key)
            except Exception:
                return None

    username = row_value(user_row, 'username')
    email = row_value(user_row, 'email')
    provider = row_value(user_row, 'provider') or 'local'
    user_id = row_value(user_row, 'id')

    session['user'] = username or email or 'user'
    if user_id is not None:
        session['user_id'] = int(user_id)
    session['provider'] = provider


@app.route('/', methods=['GET'])
def index():
    if not is_logged_in():
        return redirect(url_for('login', next=url_for('index')))

    return render_template(
        'index.html',
        qr=False,
        pdf=False,
        svg=False,
        logo=detect_nav_logo(),
        qr_data='',
        username=session.get('user', ''),
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        if is_logged_in():
            return redirect(url_for('index'))

        tab = (request.args.get('tab') or 'login').strip().lower()
        if tab not in ('login', 'signup'):
            tab = 'login'
        next_url = safe_redirect_target(request.args.get('next')) or ''
        return render_template(
            'login.html',
            tab=tab,
            next_url=next_url,
            logo=detect_nav_logo(),
            google_enabled=google_enabled(),
        )

    username = (request.form.get('username') or '').strip()
    password = request.form.get('password') or ''
    next_url = safe_redirect_target(request.form.get('next'))

    if username and password:
        conn = get_db()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE (username = ? OR email = ?) AND provider = 'local'",
                (username, username),
            ).fetchone()
        finally:
            conn.close()

        if row and row['password_hash'] and check_password_hash(row['password_hash'], password):
            set_session_user(row)
            return redirect(next_url or (url_for('index') + '#builder'))

    if username == APP_USERNAME and check_password_hash(APP_PASSWORD_HASH, password):
        session['user'] = username
        session['provider'] = 'admin'
        return redirect(next_url or (url_for('index') + '#builder'))

    flash('Invalid username or password.')
    return redirect(url_for('login', tab='login', next=next_url or ''))


@app.route('/signup', methods=['POST'])
def signup():
    username = (request.form.get('username') or '').strip()
    email = (request.form.get('email') or '').strip().lower()
    password = request.form.get('password') or ''
    confirm = request.form.get('confirm') or ''
    next_url = safe_redirect_target(request.form.get('next'))

    if not username or not email or not password:
        flash('Please fill all signup fields.')
        return redirect(url_for('login', tab='signup', next=next_url or ''))

    if password != confirm:
        flash('Passwords do not match.')
        return redirect(url_for('login', tab='signup', next=next_url or ''))

    if len(password) < 6:
        flash('Password must be at least 6 characters.')
        return redirect(url_for('login', tab='signup', next=next_url or ''))

    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (username, email),
        ).fetchone()
        if existing:
            flash('Username or email already exists.')
            return redirect(url_for('login', tab='signup', next=next_url or ''))

        pwd_hash = generate_password_hash(password)
        conn.execute(
            "INSERT INTO users (username, email, password_hash, provider, created_at) VALUES (?, ?, ?, 'local', ?)",
            (username, email, pwd_hash, now_ts()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        set_session_user(row)
    finally:
        conn.close()

    return redirect(next_url or (url_for('index') + '#builder'))


def google_enabled():
    return bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REDIRECT_URI)


def http_post_form(url, data_dict):
    body = urlencode(data_dict).encode('utf-8')
    req = Request(url, data=body, headers={'Content-Type': 'application/x-www-form-urlencoded'})
    with urlopen(req, timeout=10) as resp:
        return resp.read().decode('utf-8')


def http_get_json(url):
    req = Request(url, headers={'Accept': 'application/json'})
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode('utf-8'))


@app.route('/login/google', methods=['GET'])
def login_google():
    if not google_enabled():
        flash('Google login is not configured. Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI.')
        return redirect(url_for('login'))

    next_url = safe_redirect_target(request.args.get('next'))
    if next_url:
        session['oauth_next'] = next_url

    state = secrets.token_urlsafe(24)
    session['oauth_state'] = state

    params = {
        'client_id': GOOGLE_CLIENT_ID,
        'redirect_uri': GOOGLE_REDIRECT_URI,
        'response_type': 'code',
        'scope': 'openid email profile',
        'state': state,
        'access_type': 'online',
        'prompt': 'select_account',
    }
    return redirect('https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(params))


@app.route('/auth/google/callback', methods=['GET'])
def google_callback():
    if not google_enabled():
        abort(404)

    err = request.args.get('error')
    if err:
        flash('Google login canceled.')
        return redirect(url_for('login'))

    state = request.args.get('state', '')
    if not state or state != session.get('oauth_state'):
        flash('Login expired. Please try again.')
        return redirect(url_for('login'))

    code = request.args.get('code', '')
    if not code:
        flash('Google login failed.')
        return redirect(url_for('login'))

    try:
        token_raw = http_post_form(
            'https://oauth2.googleapis.com/token',
            {
                'code': code,
                'client_id': GOOGLE_CLIENT_ID,
                'client_secret': GOOGLE_CLIENT_SECRET,
                'redirect_uri': GOOGLE_REDIRECT_URI,
                'grant_type': 'authorization_code',
            },
        )
        token = json.loads(token_raw)
        id_token = token.get('id_token', '')
        if not id_token:
            raise ValueError('missing id_token')

        info = http_get_json('https://oauth2.googleapis.com/tokeninfo?' + urlencode({'id_token': id_token}))
        if info.get('aud') != GOOGLE_CLIENT_ID:
            raise ValueError('aud mismatch')
        if info.get('email_verified') not in ('true', True):
            raise ValueError('email not verified')

        email = (info.get('email') or '').strip().lower()
        sub = (info.get('sub') or '').strip()
        if not email or not sub:
            raise ValueError('missing identity')

        conn = get_db()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE provider = 'google' AND google_sub = ?",
                (sub,),
            ).fetchone()
            if not row:
                base_username = (email.split('@')[0] or 'user').replace('.', '').replace('-', '')
                username = base_username[:24] or 'user'
                suffix = 0
                while True:
                    clash = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
                    if not clash:
                        break
                    suffix += 1
                    username = f"{base_username[:20]}{suffix}"

                conn.execute(
                    "INSERT INTO users (username, email, provider, google_sub, created_at) VALUES (?, ?, 'google', ?, ?)",
                    (username, email, sub, now_ts()),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM users WHERE provider = 'google' AND google_sub = ?",
                    (sub,),
                ).fetchone()
        finally:
            conn.close()

        set_session_user(row)
        session.pop('oauth_state', None)
        next_url = safe_redirect_target(session.pop('oauth_next', None))
        return redirect(next_url or (url_for('index') + '#builder'))
    except (HTTPError, URLError, ValueError, json.JSONDecodeError):
        flash('Google login failed. Check configuration and try again.')
        return redirect(url_for('login'))


@app.route('/logout', methods=['POST', 'GET'])
def logout():
    session.pop('user', None)
    session.pop('user_id', None)
    session.pop('provider', None)
    return redirect(url_for('login'))


@app.route('/generate', methods=['POST'])
def generate_qr():
    if not is_logged_in():
        return redirect(url_for('login', next=url_for('index')))

    data = (request.form.get('qr_payload') or '').strip()
    if not data:
        data = (request.form.get('qr_code') or '').strip()
    if not data:
        data = build_payload_from_form(request.form)

    if not data:
        return redirect(url_for('index'))

    fill_color = parse_color(request.form.get('fill_color'), '#0f172a')
    back_color = parse_color(request.form.get('back_color'), '#ffffff')
    transparent_bg = request.form.get('transparent_bg') == 'on'
    error_level = (request.form.get('error_level') or 'M').upper()
    box_size = clamp_int(request.form.get('box_size'), default=10, min_value=4, max_value=30)
    border = clamp_int(request.form.get('border'), default=4, min_value=1, max_value=12)
    logo_scale = clamp_int(request.form.get('logo_scale'), default=20, min_value=10, max_value=35) / 100.0

    user_logo_path = None
    logo_file = request.files.get('logo')
    if logo_file and logo_file.filename and allowed_logo(logo_file.filename):
        ext = logo_file.filename.rsplit('.', 1)[1].lower()
        user_logo_path = os.path.join(app.static_folder, f'temp_logo_{uuid.uuid4().hex}.{ext}')
        logo_file.save(user_logo_path)

    qr_img = make_qr_image(
        data=data,
        fill_color=fill_color,
        back_color=back_color,
        error_level=error_level,
        box_size=box_size,
        border=border,
        transparent_bg=transparent_bg,
    )

    if user_logo_path:
        try:
            apply_logo(qr_img, user_logo_path, logo_scale)
        except Exception:
            pass

    png_path = os.path.join(app.static_folder, 'qr.png')
    qr_img.save(png_path)

    create_pdf = request.form.get('pdf') == 'on'
    pdf_path = None
    if create_pdf:
        try:
            pdf_path = os.path.join(app.static_folder, 'qr.pdf')
            qr_img.convert('RGB').save(pdf_path, 'PDF', resolution=180.0)
        except Exception:
            pdf_path = None

    create_svg = request.form.get('svg') == 'on'
    svg_path = None
    if create_svg:
        try:
            from qrcode.image.svg import SvgPathImage

            svg_qr = qrcode.QRCode(
                version=None,
                error_correction=ERROR_MAP.get(error_level, qrcode.constants.ERROR_CORRECT_M),
                box_size=box_size,
                border=border,
            )
            svg_qr.add_data(data)
            svg_qr.make(fit=True)
            svg_img = svg_qr.make_image(image_factory=SvgPathImage)
            svg_path = os.path.join(app.static_folder, 'qr.svg')
            with open(svg_path, 'wb') as f:
                f.write(svg_img.to_string())
        except Exception:
            svg_path = None

    if user_logo_path and os.path.exists(user_logo_path):
        try:
            os.remove(user_logo_path)
        except Exception:
            pass

    return render_template(
        'index.html',
        qr=True,
        pdf=create_pdf and pdf_path is not None,
        svg=create_svg and svg_path is not None,
        logo=detect_nav_logo(),
        qr_data=data,
        username=session.get('user', ''),
    )


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', '5000')), debug=False)
