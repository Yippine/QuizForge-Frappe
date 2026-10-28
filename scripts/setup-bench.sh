#!/usr/bin/env bash
# setup-bench.sh — bench 層一次性初始化（supervisor + site config + 密碼）
# 用法：從 frappe-bench 根目錄執行
#   bash apps/quizforge/scripts/setup-bench.sh
#
# 必要條件：
#   1. bench init + get-app + new-site + install-app 已完成
#   2. supervisor 已設定（bench setup supervisor）
#   3. 以 bench user 身分執行（非 root）

set -euo pipefail
BENCH_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
SITE="${1:-localhost}"

echo "=== QuizForge bench setup ==="
echo "Bench: $BENCH_DIR  Site: $SITE"

# ── 1. supervisor：注入 DEV_SERVER=true ─────────────────────────────────────
SUPERVISOR_CONF="$BENCH_DIR/config/supervisor.conf"
if grep -q 'environment=DEV_SERVER' "$SUPERVISOR_CONF" 2>/dev/null; then
    echo "[skip] supervisor DEV_SERVER already set"
else
    sed -i '/\[program:.*frappe-web\]/,/^\[/{
        /startretries/a environment=DEV_SERVER="true"
    }' "$SUPERVISOR_CONF"
    echo "[done] supervisor DEV_SERVER=true added"
    sudo supervisorctl reread && sudo supervisorctl update
    sudo supervisorctl restart "$(grep -o 'frappe-bench-web:frappe-bench-frappe-web' "$SUPERVISOR_CONF" | head -1)" 2>/dev/null || true
fi

# ── 2. common_site_config：default_site → localhost ─────────────────────────
CONFIG="$BENCH_DIR/sites/common_site_config.json"
python3 - "$CONFIG" "$SITE" << 'PYEOF'
import sys, json
path, site = sys.argv[1], sys.argv[2]
with open(path) as f:
    cfg = json.load(f)
if cfg.get("default_site") != site:
    cfg["default_site"] = site
    with open(path, "w") as f:
        json.dump(cfg, f, indent=1)
    print(f"[done] default_site set to {site}")
else:
    print(f"[skip] default_site already {site}")
PYEOF

# ── 3. 密碼設定（透過 bench console）────────────────────────────────────────
echo ""
echo "[setup] Setting account passwords..."
bench --site "$SITE" console << 'BEOF'
import frappe
from frappe.utils.password import update_password

# Administrator
update_password("Administrator", "01517124")
print("Administrator password set")

# 學員帳號（若不存在則建立）
if not frappe.db.exists("User", "yippine@leosys.com"):
    u = frappe.new_doc("User")
    u.email = "yippine@leosys.com"
    u.first_name = "Yippine"
    u.user_type = "Website User"
    u.flags.ignore_password_policy = True
    u.append("roles", {"role": "LMS Student"})
    u.insert(ignore_permissions=True)
    print("yippine@leosys.com created")
else:
    print("yippine@leosys.com already exists")

update_password("yippine@leosys.com", "01517124")
print("yippine@leosys.com password set")
frappe.db.commit()
BEOF

echo ""
echo "=== Setup complete ==="
echo "Admin:   admin / 01517124"
echo "Student: yippine@leosys.com / 01517124"
echo ""
echo "⚠️  Please change these passwords after first login."
