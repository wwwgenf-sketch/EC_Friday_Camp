"""CityHunt 導師面板 (Streamlit 版)

Leaders pick their group, tap a spot photo when the group arrives,
reveal the task, then confirm it done to unlock the next spot.
All leaders share one progress file on the server, so everyone sees
the same progress after tapping 🔄 重新整理.
"""

import base64
import copy
import io
import json
import threading
from pathlib import Path

import streamlit as st
from PIL import Image, ImageFilter

APP_DIR = Path(__file__).parent
DEFAULT_FILE = APP_DIR / "spots.json"          # default setup, committed to GitHub
DATA_DIR = APP_DIR / "data"
STATE_FILE = DATA_DIR / "state.json"           # live setup + progress (not committed)
MAX_PX = 700                                   # photos are shrunk to this size

st.set_page_config(page_title="CityHunt 導師面板", page_icon="🏙️", layout="wide")


# ---------------------------------------------------------------- storage
@st.cache_resource
def file_lock() -> threading.Lock:
    """One lock shared by every session, so two leaders can't overwrite each other."""
    return threading.Lock()


def empty_progress(groups):
    return {g: {"done": [], "revealed": [], "colour": 0} for g in groups}


def load_default():
    data = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    data["progress"] = empty_progress(data["settings"]["groups"])
    return data


def normalise(data):
    """Make sure every group has a progress entry and every field exists."""
    data.setdefault("settings", {})
    s = data["settings"]
    s.setdefault("sequential", True)
    s.setdefault("groups", ["A組", "B組", "C組"])
    s.setdefault("colour_target", 10)
    data.setdefault("spots", [])
    for sp in data["spots"]:
        for k in ("name", "task", "note", "photo", "wide"):
            sp.setdefault(k, "")
    prog = data.setdefault("progress", {})
    for g in s["groups"]:
        prog.setdefault(g, {"done": [], "revealed": [], "colour": 0})
    return data


def load_state():
    with file_lock():
        if STATE_FILE.exists():
            try:
                return normalise(json.loads(STATE_FILE.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                pass
        return normalise(load_default())


def save_state(data):
    with file_lock():
        DATA_DIR.mkdir(exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(STATE_FILE)


def update(fn):
    """Read the newest state, apply fn, save. Avoids losing other leaders' clicks."""
    data = load_state()
    fn(data)
    save_state(data)
    return data


# ---------------------------------------------------------------- images
def shrink_to_data_url(uploaded) -> str:
    img = Image.open(uploaded)
    img = img.convert("RGB")
    img.thumbnail((MAX_PX, MAX_PX))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def open_image(src: str):
    """src can be a data URL (uploaded in the app) or a path inside the repo, e.g. images/loc1.jpg."""
    if not src:
        return None
    try:
        if src.startswith("data:"):
            raw = base64.b64decode(src.split(",", 1)[1])
            return Image.open(io.BytesIO(raw))
        p = APP_DIR / src
        if p.exists():
            return Image.open(p)
    except Exception:
        return None
    return None


@st.cache_data(show_spinner=False)
def blurred(src: str):
    img = open_image(src)
    if img is None:
        return None
    return img.convert("RGB").filter(ImageFilter.GaussianBlur(18))


def show_photo(src, locked=False, caption=None):
    img = blurred(src) if locked else open_image(src)
    if img is None:
        st.markdown(
            "<div class='ph'>🔒</div>" if locked else "<div class='ph'>📷 未有相片</div>",
            unsafe_allow_html=True,
        )
    else:
        st.image(img, width="stretch", caption=caption)


# ---------------------------------------------------------------- logic
def spot_status(data, group, idx):
    """Return 'done', 'open' or 'locked' for spot idx of a group."""
    spots = data["spots"]
    done = set(data["progress"][group]["done"])
    sid = spots[idx]["id"]
    if sid in done:
        return "done"
    if not data["settings"]["sequential"]:
        return "open"
    first_undone = next((i for i, s in enumerate(spots) if s["id"] not in done), None)
    return "open" if idx == first_undone else "locked"


def new_id(data):
    used = {s["id"] for s in data["spots"]}
    n = 1
    while f"loc{n}" in used:
        n += 1
    return f"loc{n}"


# ---------------------------------------------------------------- styles
st.markdown(
    """
<style>
.block-container {padding-top: 1.2rem; max-width: 1100px;}
.ph {aspect-ratio: 16/9; border-radius: 10px; background: #e9edf2; color: #6b7480;
     display:flex; align-items:center; justify-content:center; font-size: 1.1rem;}
.task {background:#fff4e5; border-left: 6px solid #f59e0b; padding: 14px 16px;
       border-radius: 8px; font-size: 1.25rem; line-height: 1.6; color:#222;}
.tag {display:inline-block; background:#e0ecff; color:#1d4ed8; padding:2px 10px;
      border-radius: 999px; font-size: .85rem; margin-bottom:6px;}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------- dialog
@st.dialog("📍 地點", width="large")
def spot_dialog(group, sid):
    data = load_state()
    ids = [s["id"] for s in data["spots"]]
    if sid not in ids:
        st.warning("呢個地點已被刪除。")
        return
    idx = ids.index(sid)
    sp = data["spots"][idx]
    status = spot_status(data, group, idx)
    prog = data["progress"][group]

    st.subheader(f"第 {idx + 1} 站：{sp['name']}")
    show_photo(sp["photo"], caption="近鏡（俾組員睇）")
    if sp["wide"]:
        with st.expander("🔭 遠鏡（導師確認地點用）"):
            show_photo(sp["wide"])

    revealed = sid in prog["revealed"] or status == "done"
    if not revealed:
        if st.button("👁 到達！揭曉任務", type="primary", width="stretch"):
            update(lambda d: d["progress"][group]["revealed"].append(sid))
            st.rerun(scope="fragment")
    else:
        if sp["note"]:
            st.markdown(f"<span class='tag'>{sp['note']}</span>", unsafe_allow_html=True)
        st.markdown(f"<div class='task'>{sp['task']}</div>", unsafe_allow_html=True)
        st.write("")
        if status == "done":
            st.success("✅ 已完成")
            if st.button("↩️ 取消完成（之後嘅站會重新上鎖）", width="stretch"):
                def undo(d):
                    p = d["progress"][group]
                    order = [s["id"] for s in d["spots"]]
                    cut = order.index(sid)
                    later = set(order[cut:]) if d["settings"]["sequential"] else {sid}
                    p["done"] = [x for x in p["done"] if x not in later]
                    p["revealed"] = [x for x in p["revealed"] if x not in later or x == sid]
                update(undo)
                st.rerun()
        else:
            if st.button("✔ 完成並確認", type="primary", width="stretch"):
                def finish(d):
                    p = d["progress"][group]
                    if sid not in p["done"]:
                        p["done"].append(sid)
                update(finish)
                st.rerun()


# ---------------------------------------------------------------- admin check
def admin_password():
    try:
        return st.secrets.get("admin_password", "")
    except Exception:
        return ""


def is_admin():
    pw = admin_password()
    if not pw:
        return True  # no password set: setup is open (fine for local testing)
    if st.session_state.get("admin_ok"):
        return True
    entered = st.text_input("設定模式密碼", type="password")
    if entered:
        if entered == pw:
            st.session_state.admin_ok = True
            st.rerun()
        st.error("密碼錯誤")
    return False


# ---------------------------------------------------------------- pages
def leader_page(data):
    groups = data["settings"]["groups"]
    c1, c2, c3 = st.columns([2, 2, 1])
    with c1:
        default = groups.index(st.session_state.get("group", groups[0])) if st.session_state.get("group") in groups else 0
        group = st.selectbox("你帶邊組？", groups, index=default)
        st.session_state.group = group
    prog = data["progress"][group]
    total = len(data["spots"])
    n_done = len([s for s in data["spots"] if s["id"] in prog["done"]])
    with c2:
        if total and n_done == total:
            st.metric("進度", "🎉 全部完成！")
        else:
            st.metric("進度", f"📍 {n_done}/{total}")
    with c3:
        st.write("")
        if st.button("🔄 重新整理", width="stretch"):
            st.rerun()

    # colour hunt counter
    target = data["settings"]["colour_target"]
    cc1, cc2, cc3 = st.columns([3, 1, 1])
    cc1.markdown(f"**🎨 顏色相：{prog['colour']} / {target}**")
    if cc2.button("－1", width="stretch"):
        update(lambda d: d["progress"][group].__setitem__("colour", max(0, d["progress"][group]["colour"] - 1)))
        st.rerun()
    if cc3.button("＋1", width="stretch"):
        update(lambda d: d["progress"][group].__setitem__("colour", min(target, d["progress"][group]["colour"] + 1)))
        st.rerun()

    st.divider()
    if not data["spots"]:
        st.info("未有地點，請去設定模式新增。")
        return

    cols_per_row = 3
    for row_start in range(0, total, cols_per_row):
        cols = st.columns(cols_per_row)
        for j, idx in enumerate(range(row_start, min(row_start + cols_per_row, total))):
            sp = data["spots"][idx]
            status = spot_status(data, group, idx)
            with cols[j]:
                with st.container(border=True):
                    show_photo(sp["photo"], locked=(status == "locked"))
                    if status == "locked":
                        st.markdown(f"**{idx + 1}. ???**")
                        st.button("🔒 未解鎖", key=f"b_{sp['id']}", disabled=True, width="stretch")
                    elif status == "done":
                        st.markdown(f"**{idx + 1}. {sp['name']}** ✅")
                        if st.button("查看", key=f"b_{sp['id']}", width="stretch"):
                            spot_dialog(group, sp["id"])
                    else:
                        st.markdown(f"**{idx + 1}. {sp['name']}** 🟠 而家呢站")
                        if st.button("📍 打開", key=f"b_{sp['id']}", type="primary", width="stretch"):
                            spot_dialog(group, sp["id"])


def setup_page(data):
    if not is_admin():
        return

    st.subheader("整體設定")
    with st.form("settings"):
        groups_txt = st.text_input("組名（用逗號分隔）", ", ".join(data["settings"]["groups"]))
        seq = st.checkbox("按順序解鎖", value=data["settings"]["sequential"])
        target = st.number_input("顏色相目標數量", 1, 50, int(data["settings"]["colour_target"]))
        if st.form_submit_button("💾 儲存設定"):
            groups = [g.strip() for g in groups_txt.replace("，", ",").split(",") if g.strip()]
            def apply(d):
                d["settings"].update(groups=groups or ["A組"], sequential=seq, colour_target=int(target))
                normalise(d)
            update(apply)
            st.success("已儲存")
            st.rerun()

    st.subheader("地點")
    for idx, sp in enumerate(data["spots"]):
        with st.expander(f"{idx + 1}. {sp['name']} — {sp['task'][:24]}"):
            with st.form(f"f_{sp['id']}"):
                name = st.text_input("地點名稱（只有導師見到）", sp["name"])
                task = st.text_area("任務", sp["task"])
                note = st.text_input("備註 / 類別", sp["note"])
                pc, wc = st.columns(2)
                with pc:
                    show_photo(sp["photo"])
                    photo = st.file_uploader("近鏡相（導師撳嘅相）", type=["jpg", "jpeg", "png", "webp"], key=f"p_{sp['id']}")
                    rm_photo = st.checkbox("移除近鏡相", key=f"rp_{sp['id']}")
                with wc:
                    show_photo(sp["wide"])
                    wide = st.file_uploader("遠鏡相（選填）", type=["jpg", "jpeg", "png", "webp"], key=f"w_{sp['id']}")
                    rm_wide = st.checkbox("移除遠鏡相", key=f"rw_{sp['id']}")
                if st.form_submit_button("💾 儲存呢個地點", type="primary"):
                    new_photo = shrink_to_data_url(photo) if photo else ("" if rm_photo else None)
                    new_wide = shrink_to_data_url(wide) if wide else ("" if rm_wide else None)
                    def apply(d, sid=sp["id"]):
                        for s in d["spots"]:
                            if s["id"] == sid:
                                s.update(name=name, task=task, note=note)
                                if new_photo is not None:
                                    s["photo"] = new_photo
                                if new_wide is not None:
                                    s["wide"] = new_wide
                    update(apply)
                    st.success("已儲存")
                    st.rerun()
            b1, b2, b3 = st.columns(3)
            if b1.button("⬆️ 上移", key=f"up_{sp['id']}", disabled=idx == 0, width="stretch"):
                def up(d, i=idx):
                    d["spots"][i - 1], d["spots"][i] = d["spots"][i], d["spots"][i - 1]
                    d["progress"] = empty_progress(d["settings"]["groups"])
                update(up)
                st.rerun()
            if b2.button("⬇️ 下移", key=f"dn_{sp['id']}", disabled=idx == len(data["spots"]) - 1, width="stretch"):
                def dn(d, i=idx):
                    d["spots"][i + 1], d["spots"][i] = d["spots"][i], d["spots"][i + 1]
                    d["progress"] = empty_progress(d["settings"]["groups"])
                update(dn)
                st.rerun()
            if b3.button("🗑 刪除", key=f"del_{sp['id']}", width="stretch"):
                def rm(d, sid=sp["id"]):
                    d["spots"] = [s for s in d["spots"] if s["id"] != sid]
                    for p in d["progress"].values():
                        p["done"] = [x for x in p["done"] if x != sid]
                        p["revealed"] = [x for x in p["revealed"] if x != sid]
                update(rm)
                st.rerun()
    st.caption("⚠️ 上移 / 下移會清除所有組嘅進度。")

    if st.button("＋ 新增地點"):
        def add(d):
            sid = new_id(d)
            d["spots"].append({"id": sid, "name": f"Location {len(d['spots']) + 1}",
                               "task": "", "note": "", "photo": "", "wide": ""})
        update(add)
        st.rerun()

    st.divider()
    st.subheader("備份 / 還原")
    st.download_button(
        "⬇️ 匯出 JSON（包括相片同進度）",
        json.dumps(data, ensure_ascii=False, indent=2),
        file_name="cityhunt_backup.json",
        mime="application/json",
    )
    up = st.file_uploader("⬆️ 匯入 JSON", type=["json"], key="import")
    if up and st.button("確認匯入（會覆蓋現有資料）"):
        try:
            new = normalise(json.loads(up.getvalue().decode("utf-8")))
            save_state(new)
            st.success("已匯入")
            st.rerun()
        except Exception as e:
            st.error(f"匯入失敗：{e}")

    st.divider()
    st.subheader("重設")
    r1, r2 = st.columns(2)
    if r1.button("🔄 清除所有組進度", width="stretch"):
        update(lambda d: d.__setitem__("progress", empty_progress(d["settings"]["groups"])))
        st.success("進度已清除")
        st.rerun()
    if r2.button("♻️ 還原到 spots.json 預設", width="stretch"):
        save_state(load_default())
        st.success("已還原預設")
        st.rerun()


# ---------------------------------------------------------------- main
data = load_state()
st.title("🏙️ CityHunt 導師面板")
mode = st.segmented_control("模式", ["▶️ 導師模式", "⚙️ 設定模式"], default="▶️ 導師模式",
                            label_visibility="collapsed") or "▶️ 導師模式"
if mode == "⚙️ 設定模式":
    setup_page(data)
else:
    leader_page(data)
