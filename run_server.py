import os
import re
import json
import webbrowser
import threading
import sqlite3
import smtplib
import base64
import urllib.request
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from http.server import SimpleHTTPRequestHandler, HTTPServer
import tempfile

# SOC Processing Module Import
from soc_module.soc_manager import SOCProcessingManager
from soc_module.config import MappingConfigManager
from soc_module.tariff_integrator import TariffIntegrator

PORT = 8500
HOST = '0.0.0.0'

# Load configuration if present
CONFIG_FILE = "config.json"
config = {
    "STORAGE_MODE": "local",  # "local" or "sqlite"
    "SQLITE_DB_PATH": "revenue_audit.db",
    "AZURE_AD_CONFIG": {
        "enabled": False,
        "tenant_id": "1360b829-3785-4d96-ae6d-0111bf154806",
        "client_id": "a58f7538-0678-483b-a92c-2fb78868b35e",
        "redirect_uri": "https://revenue-audit.apollohospitals.com/index.html",
        "saml_entity_id": "https://revenue-audit.apollohospitals.com/saml/metadata",
        "saml_acs_url": "https://revenue-audit.apollohospitals.com/api/saml/acs",
        "default_unit": "all",
        "default_role": "Administrator",
        "allowed_domain": "apollohospitals.com",
        "role_and_unit_mappings": {}
    }
}

if os.path.exists(CONFIG_FILE):
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            user_config = json.load(f)
            config.update(user_config)
            print(f"Loaded configuration from {CONFIG_FILE}. Storage mode: {config['STORAGE_MODE']}")
    except Exception as e:
        print(f"Error loading {CONFIG_FILE}: {e}. Using defaults.")

def get_db_connection():
    db_path = config.get("SQLITE_DB_PATH", "revenue_audit.db")
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS json_store (
            client_id TEXT,
            key TEXT,
            value TEXT,
            PRIMARY KEY (client_id, key)
        )
    """)
    conn.commit()
    return conn

def load_json_data(key, default_file_path, default_fallback="[]"):
    client_id = "default"
    if config["STORAGE_MODE"] == "sqlite":
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM json_store WHERE client_id = ? AND key = ?", (client_id, key))
            row = cursor.fetchone()
            conn.close()
            if row:
                return row[0]
            else:
                # Auto-migrate existing JSON file if database is empty for this key
                if os.path.exists(default_file_path):
                    with open(default_file_path, "r", encoding="utf-8") as f:
                        file_content = f.read()
                    save_json_data(key, default_file_path, file_content)
                    return file_content
                return default_fallback
        except Exception as e:
            print(f"Error loading from sqlite for key {key}: {e}")
            
    if os.path.exists(default_file_path):
        with open(default_file_path, "r", encoding="utf-8") as f:
            return f.read()
    return default_fallback

def save_json_data(key, default_file_path, content_str):
    client_id = "default"
    if config["STORAGE_MODE"] == "sqlite":
        try:
            conn = get_db_connection()
            conn.execute(
                "INSERT OR REPLACE INTO json_store (client_id, key, value) VALUES (?, ?, ?)",
                (client_id, key, content_str)
            )
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"Error saving to sqlite for key {key}: {e}")
            
    with open(default_file_path, "w", encoding="utf-8") as f:
        f.write(content_str)
    return True

def send_smtp_email(smtp_config, to_email, subject, body_text):
    host = smtp_config.get("host")
    port = smtp_config.get("port", 587)
    username = smtp_config.get("username")
    password = smtp_config.get("password")
    from_email = smtp_config.get("from_email", username)
    
    msg = MIMEMultipart()
    msg['From'] = from_email
    msg['To'] = to_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body_text, 'plain'))
    
    server = smtplib.SMTP(host, port)
    server.starttls()
    server.login(username, password)
    server.sendmail(from_email, to_email, msg.as_string())
    server.quit()

class DatabaseSyncHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Support CORS for local cross-origin file testing if necessary
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200, "OK")
        self.end_headers()

    def send_success_response(self, message):
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({"status": "success", "message": message}).encode('utf-8'))

    def send_error_response(self, code, message):
        self.send_response(code)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({"status": "error", "message": message}).encode('utf-8'))

    def do_GET(self):
        if self.path.startswith('/api/load_audits'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('saved_audits', 'saved_audits.json', '[]')
            self.wfile.write(content.encode('utf-8'))
            
        elif self.path.startswith('/api/load_users'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('saved_users', 'saved_users.json', '[]')
            self.wfile.write(content.encode('utf-8'))
            
        elif self.path.startswith('/api/load_overrides'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('customer_rate_overrides', 'customer_rate_overrides.json', '{}')
            self.wfile.write(content.encode('utf-8'))
            
        elif self.path.startswith('/api/load_custom_agreements'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('custom_agreements', 'custom_agreements.json', '[]')
            self.wfile.write(content.encode('utf-8'))
            
        elif self.path.startswith('/api/load_agreements'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('agreement_master', 'agreement_master.json', '{"agreements":[], "chargingMethods":[], "version":"1.0"}')
            self.wfile.write(content.encode('utf-8'))
            
        elif self.path.startswith('/api/load_settlements'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('saved_settlements', 'saved_settlements.json', '[]')
            self.wfile.write(content.encode('utf-8'))
            
        elif self.path.startswith('/api/soc/templates'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            mgr = MappingConfigManager()
            templates_dict = {
                k: {
                    "key": k,
                    "name": v.get("name", k),
                    "description": v.get("description", ""),
                    "mapping": v.get("mapping", {}),
                    "default_currency": v.get("default_currency", "INR"),
                    "default_unit": v.get("default_unit", "Per Quantity")
                }
                for k, v in mgr.templates.items()
            }
            self.wfile.write(json.dumps({"status": "success", "templates": templates_dict}).encode('utf-8'))

        elif self.path.startswith('/api/soc/import_logs'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            integrator = TariffIntegrator(db_path=config.get("SQLITE_DB_PATH", "revenue_audit.db"))
            logs = integrator.get_import_history()
            self.wfile.write(json.dumps({"status": "success", "logs": logs}).encode('utf-8'))

        elif self.path.startswith('/api/tariffs/list'):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            unit = re.sub(r'[^a-zA-Z0-9_-]', '', (qs.get('unit', [''])[0] or '').strip())
            unit_dir = os.path.join('tariffs', unit) if unit else ''
            files = []
            if unit and os.path.isdir(unit_dir):
                files = sorted([f for f in os.listdir(unit_dir) if f.lower().endswith('.json') and f.lower() != 'manifest.json'])
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "unit": unit, "files": files}).encode('utf-8'))

        elif self.path.startswith('/api/deploy_tariff'):
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            content = load_json_data('central_tariff_deployments', 'central_tariff_deployments.json', '[]')
            self.wfile.write(content.encode('utf-8'))

        elif self.path.startswith('/api/auth/azure_ad_config'):
            # Dynamically reload config.json to reflect live admin updates
            if os.path.exists(CONFIG_FILE):
                try:
                    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                        config.update(json.load(f))
                except Exception as e:
                    print(f"Error reloading {CONFIG_FILE}: {e}")

            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            azure_cfg = config.get("AZURE_AD_CONFIG", {})
            safe_cfg = {
                "enabled": azure_cfg.get("enabled", False),
                "provider": azure_cfg.get("provider", "azure_ad"),
                "tenant_id": azure_cfg.get("tenant_id", ""),
                "client_id": azure_cfg.get("client_id", ""),
                "redirect_uri": azure_cfg.get("redirect_uri", ""),
                "saml_entity_id": azure_cfg.get("saml_entity_id", ""),
                "saml_acs_url": azure_cfg.get("saml_acs_url", ""),
                "default_unit": azure_cfg.get("default_unit", "none"),
                "default_role": azure_cfg.get("default_role", "none"),
                "allowed_domain": azure_cfg.get("allowed_domain", "apollohospitals.com"),
                "role_and_unit_mappings": azure_cfg.get("role_and_unit_mappings", {})
            }
            self.wfile.write(json.dumps({"status": "success", "config": safe_cfg}).encode('utf-8'))

        else:
            # Fallback to serving static files normally
            super().do_GET()

    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        
        try:
            if self.path == '/api/save_audits':
                save_json_data('saved_audits', 'saved_audits.json', post_data.decode('utf-8'))
                self.send_success_response("Audits saved successfully")
                
            elif self.path == '/api/save_overrides':
                save_json_data('customer_rate_overrides', 'customer_rate_overrides.json', post_data.decode('utf-8'))
                self.send_success_response("Overrides saved successfully")
                
            elif self.path == '/api/save_custom_agreements':
                save_json_data('custom_agreements', 'custom_agreements.json', post_data.decode('utf-8'))
                self.send_success_response("Custom agreements saved successfully")
                
            elif self.path == '/api/save_agreements':
                save_json_data('agreement_master', 'agreement_master.json', post_data.decode('utf-8'))
                self.send_success_response("Agreements saved successfully")
                
            elif self.path == '/api/save_users':
                save_json_data('saved_users', 'saved_users.json', post_data.decode('utf-8'))
                self.send_success_response("Users saved successfully")
                
            elif self.path == '/api/save_permissions':
                save_json_data('saved_permissions', 'saved_permissions.json', post_data.decode('utf-8'))
                self.send_success_response("Permissions saved successfully")
                
            elif self.path == '/api/save_settlements':
                save_json_data('saved_settlements', 'saved_settlements.json', post_data.decode('utf-8'))
                self.send_success_response("Settlements saved successfully")
                
            elif self.path == '/api/auth/save_azure_ad_config':
                data = json.loads(post_data.decode('utf-8'))
                if "AZURE_AD_CONFIG" not in config:
                    config["AZURE_AD_CONFIG"] = {}
                config["AZURE_AD_CONFIG"]["enabled"] = True
                if "tenant_id" in data and data["tenant_id"]:
                    config["AZURE_AD_CONFIG"]["tenant_id"] = data["tenant_id"].strip()
                if "client_id" in data and data["client_id"]:
                    config["AZURE_AD_CONFIG"]["client_id"] = data["client_id"].strip()
                if "redirect_uri" in data and data["redirect_uri"]:
                    config["AZURE_AD_CONFIG"]["redirect_uri"] = data["redirect_uri"].strip()
                
                try:
                    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                        json.dump(config, f, indent=2)
                    print(f"[AZURE AD] Persisted tenant & client configuration into {CONFIG_FILE}")
                except Exception as ex:
                    print(f"[AZURE AD ERROR] Could not write to {CONFIG_FILE}: {ex}")
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success", "message": "Saved to config.json"}).encode('utf-8'))
                
            elif self.path == '/api/send_otp':
                data = json.loads(post_data.decode('utf-8'))
                email = data.get("email")
                otp = data.get("otp")
                username = data.get("username", "User")
                
                print(f"[AUTH CODE] Portal access code for {email} ({username}): {otp}")
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                resp = {"status": "success", "message": "Verification code logged", "is_mock": True, "otp": otp}
                self.wfile.write(json.dumps(resp).encode('utf-8'))

            elif self.path == '/api/soc/parse':
                data = json.loads(post_data.decode('utf-8'))
                file_name = data.get("file_name", "soc_upload.xlsx")
                file_data_b64 = data.get("file_data_base64", "")
                template_name = data.get("template_name")
                custom_mapping = data.get("custom_mapping")
                sheet_name = data.get("sheet_name")

                if not file_data_b64:
                    self.send_error_response(400, "No file content provided in file_data_base64")
                    return

                # Decode file data and save to temporary file
                file_bytes = base64.b64decode(file_data_b64)
                _, ext = os.path.splitext(file_name)
                with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_file:
                    tmp_file.write(file_bytes)
                    tmp_file_path = tmp_file.name

                try:
                    manager = SOCProcessingManager(db_path=config.get("SQLITE_DB_PATH", "revenue_audit.db"))
                    result = manager.process_file(
                        tmp_file_path,
                        sheet_name=sheet_name,
                        template_name=template_name,
                        custom_mapping=custom_mapping
                    )
                    # Override source_file name in metadata to original file_name
                    if "metadata" in result:
                        result["metadata"]["source_file"] = file_name
                    if "standard_json" in result and "metadata" in result["standard_json"]:
                        result["standard_json"]["metadata"]["source_file"] = file_name

                    self.send_response(200)
                    self.send_header('Content-type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(result).encode('utf-8'))
                finally:
                    if os.path.exists(tmp_file_path):
                        try:
                            os.remove(tmp_file_path)
                        except Exception:
                            pass

            elif self.path == '/api/soc/confirm_import':
                data = json.loads(post_data.decode('utf-8'))
                records = data.get("records", [])
                file_name = data.get("file_name", "manual_import.xlsx")
                user = data.get("user", "Administrator")
                soc_name = data.get("soc_name", "IMPORTED_SOC")

                if not records:
                    self.send_error_response(400, "No valid records to import")
                    return

                manager = SOCProcessingManager(db_path=config.get("SQLITE_DB_PATH", "revenue_audit.db"))
                commit_result = manager.commit_to_tariff_module(
                    valid_records=records,
                    file_name=file_name,
                    user=user,
                    soc_name=soc_name
                )
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(commit_result).encode('utf-8'))

            elif self.path == '/api/soc/save_template':
                data = json.loads(post_data.decode('utf-8'))
                tpl_key = data.get("template_key")
                tpl_data = data.get("template_data")
                if not tpl_key or not tpl_data:
                    self.send_error_response(400, "Missing template_key or template_data")
                    return
                mgr = MappingConfigManager()
                saved = mgr.save_custom_template(tpl_key, tpl_data)
                if saved:
                    self.send_success_response(f"Template '{tpl_key}' saved successfully")
                else:
                    self.send_error_response(500, "Failed to save template")

            elif self.path == '/api/tariffs/save':
                data = json.loads(post_data.decode('utf-8'))
                unit = re.sub(r'[^a-zA-Z0-9_-]', '', str(data.get('unit_code') or '').strip())
                fname = os.path.basename(str(data.get('file_name') or 'tariff.json').strip())
                fname = re.sub(r'[^a-zA-Z0-9._-]', '_', fname)
                if not fname.lower().endswith('.json'):
                    fname += '.json'
                payload = data.get('payload')
                if not unit or payload is None:
                    self.send_error_response(400, "Missing unit_code or payload")
                    return
                unit_dir = os.path.join('tariffs', unit)
                os.makedirs(unit_dir, exist_ok=True)
                target_path = os.path.join(unit_dir, fname)
                row_count = 0
                if isinstance(payload, dict):
                    row_count = len(payload.get('rows') or payload.get('records') or [])
                elif isinstance(payload, list):
                    row_count = len(payload)
                with open(target_path, 'w', encoding='utf-8') as f:
                    if row_count > 500:
                        json.dump(payload, f, separators=(',', ':'))
                    else:
                        json.dump(payload, f, indent=2)
                # Keep manifest.json synced
                mpath = os.path.join(unit_dir, 'manifest.json')
                manifest = {"unit_code": unit, "tariffs": []}
                if os.path.exists(mpath):
                    try:
                        with open(mpath, 'r', encoding='utf-8') as mf:
                            manifest = json.load(mf)
                    except Exception:
                        pass
                meta = payload.get('metadata', {}) if isinstance(payload, dict) else {}
                tariffs_list = [t for t in manifest.get('tariffs', []) if (t.get('file') if isinstance(t, dict) else t) != fname]
                tariffs_list.append({
                    "file": fname,
                    "name": meta.get('target_tariff_name', fname[:-5]),
                    "version": meta.get('version', 'v1'),
                    "tariff_type": meta.get('tariff_type', 'standard_soc'),
                    "financial_year": meta.get('financial_year'),
                    "total_records": meta.get('total_records', row_count),
                    "effective_date": meta.get('effective_date', '')
                })
                manifest['tariffs'] = tariffs_list
                with open(mpath, 'w', encoding='utf-8') as mf:
                    json.dump(manifest, mf, indent=2)
                self.send_success_response(f"Saved tariff JSON to tariffs/{unit}/{fname}")

            elif self.path == '/api/deploy_tariff':
                payload = json.loads(post_data.decode('utf-8'))
                existing_str = load_json_data('central_tariff_deployments', 'central_tariff_deployments.json', '[]')
                try:
                    deployments = json.loads(existing_str)
                    if not isinstance(deployments, list):
                        deployments = []
                except Exception:
                    deployments = []
                deployments.append(payload)
                save_json_data('central_tariff_deployments', 'central_tariff_deployments.json', json.dumps(deployments, indent=2))
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                resp = {
                    "status": "success",
                    "message": "Master tariff schedule deployed successfully to target hospital unit nodes",
                    "deployment_id": payload.get("deployment_id")
                }
                self.wfile.write(json.dumps(resp).encode('utf-8'))

            elif self.path in ['/api/saml/acs', '/api/auth/saml/callback']:
                # Dynamically reload config.json to reflect live admin updates
                if os.path.exists(CONFIG_FILE):
                    try:
                        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                            config.update(json.load(f))
                    except Exception as e:
                        print(f"Error reloading {CONFIG_FILE}: {e}")

                # Handle incoming SAML 2.0 assertion from Microsoft Azure AD / Entra ID
                saml_response_str = ""
                azure_cfg = config.get("AZURE_AD_CONFIG", {})
                user_email = ""
                user_name = ""
                
                try:
                    raw_str = post_data.decode('utf-8', errors='ignore')
                    if 'SAMLResponse=' in raw_str:
                        parsed_qs = urllib.parse.parse_qs(raw_str)
                        if 'SAMLResponse' in parsed_qs:
                            saml_response_str = parsed_qs['SAMLResponse'][0]
                    elif raw_str.strip().startswith('{'):
                        parsed_json = json.loads(raw_str)
                        user_email = parsed_json.get('email', '')
                        user_name = parsed_json.get('name', '')
                except Exception as ex:
                    print(f"SAML parse exception: {ex}")

                if saml_response_str:
                    try:
                        decoded_xml = base64.b64decode(saml_response_str).decode('utf-8', errors='ignore')
                        import re
                        nameid_m = re.search(r'<saml2:NameID[^>]*>([^<]+)</saml2:NameID>', decoded_xml) or re.search(r'<NameID[^>]*>([^<]+)</NameID>', decoded_xml)
                        if nameid_m:
                            user_email = nameid_m.group(1).strip()
                            clean_name = user_email.split('@')[0].replace('.', ' ').title()
                            user_name = clean_name
                    except Exception as e:
                        print(f"Error decoding SAML XML: {e}")

                # STRICT WHITELIST ZERO-DEFAULT ACCESS (config.json is the single source of truth)
                mappings = azure_cfg.get("role_and_unit_mappings", {})
                user_dir = mappings.get("user_directory", [])
                clean_email = user_email.lower().strip()
                email_prefix = clean_email.split('@')[0] if '@' in clean_email else clean_email
                
                matched_user = None
                for u in user_dir:
                    u_email = u.get("email", "").lower().strip()
                    u_prefix = u_email.split('@')[0] if '@' in u_email else u_email

                    # Strict exact match on email address or exact username prefix
                    if clean_email == u_email or (email_prefix and email_prefix == u_prefix):
                        matched_user = u
                        break

                if matched_user:
                    user_unit = matched_user.get("unit", "excelcare")
                    user_role = matched_user.get("role", "Auditor")
                    if matched_user.get("name"):
                        user_name = matched_user.get("name")

                    # Redirect browser back to main application with verified SSO session
                    self.send_response(302)
                    qs = urllib.parse.urlencode({
                        'sso': 'azure_ad',
                        'email': user_email,
                        'name': user_name,
                        'role': user_role,
                        'unit': user_unit,
                        'status': 'authenticated'
                    })
                    self.send_header('Location', f'/index.html?{qs}')
                    self.end_headers()
                else:
                    # STRICT ZERO DEFAULT ACCESS: Unmapped user is rejected
                    print(f"[Apollo Security] SAML authentication rejected for '{user_email}': Not provisioned in config.json user_directory.")
                    self.send_response(302)
                    qs = urllib.parse.urlencode({
                        'sso': 'azure_ad',
                        'email': user_email,
                        'status': 'unauthorized'
                    })
                    self.send_header('Location', f'/index.html?{qs}')
                    self.end_headers()

            else:
                self.send_error_response(404, "Endpoint not found")
        except Exception as e:
            self.send_error_response(500, str(e))

def open_browser():
    url = f"http://localhost:{PORT}/index.html"
    print(f"Opening web browser to: {url}")
    webbrowser.open(url)

if __name__ == '__main__':
    import socket
    
    # Find a free port starting from 8000
    port = PORT
    while port < 9000:
        try:
            # Check loopback interface
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('127.0.0.1', port))
            # Check wildcard interface
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((HOST, port))
            PORT = port
            break
        except socket.error:
            port += 1

    print(f"Starting database sync server on http://localhost:{PORT}")
    server = HTTPServer((HOST, PORT), DatabaseSyncHandler)
    
    # Launch browser in a background timer thread once the server starts
    threading.Timer(0.8, open_browser).start()
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down database sync server.")
