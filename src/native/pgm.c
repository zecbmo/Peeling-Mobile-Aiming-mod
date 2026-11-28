// libpgm.so - Peglin aim mod runtime (settings menu, relative aim maths, tap-to-fire).
// Loaded by libil2cpp.so (its DT_NEEDED "liblog.so" entry was renamed to "libpgm.so";
// this library depends on liblog.so in turn). Freestanding: no libc calls.
#include "offsets.h"

typedef unsigned long u64;
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef struct { float x, y, w, h; } Rect;

extern void il2cpp_init(const char *);
extern void *il2cpp_domain_get(void);
extern void **il2cpp_domain_get_assemblies(void *domain, u64 *size);
extern void *il2cpp_assembly_get_image(void *assembly);
extern void *il2cpp_class_from_name(void *image, const char *ns, const char *name);
extern void *il2cpp_class_get_type(void *klass);
extern void *il2cpp_type_get_object(void *type);
extern void *il2cpp_object_new(void *klass);
extern void *il2cpp_string_new(const char *s);
extern void il2cpp_runtime_class_init(void *klass);
extern u32 il2cpp_gchandle_new(void *obj, int pinned);
extern void *il2cpp_gchandle_get_target(u32 handle);
extern void il2cpp_gchandle_free(u32 handle);

__attribute__((visibility("hidden"))) void *memset(void *d, int c, u64 n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
__attribute__((visibility("hidden"))) void *memcpy(void *d, const void *s, u64 n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }

static u64 B;  // libil2cpp load base
#define F(T, rva) ((T)(B + (rva)))

// ---- game / engine functions (MethodInfo* passed as 0) ----
typedef int   (*fn_i_v)(void *);
typedef float (*fn_f_v)(void *);
typedef void *(*fn_p_v)(void *);
typedef void *(*fn_p_v2)(void *, void *);
typedef void  (*fn_v_p)(void *, void *);
typedef void  (*fn_v_pb)(void *, int, void *);
typedef u8    (*fn_b_p)(void *, void *);
typedef void  (*fn_rot)(void *, float, int, void *);
typedef u8    (*fn_btn)(Rect, void *, void *);
typedef void  (*fn_lbl)(Rect, void *, void *);
typedef void  (*fn_ctor_s)(void *, void *, void *);
typedef void *(*fn_addc)(void *, void *, void *);
typedef float (*fn_getf)(void *, float, void *);
typedef void  (*fn_setf)(void *, float, void *);
typedef int   (*fn_geti)(void *, int, void *);
typedef void  (*fn_seti)(void *, int, void *);
typedef void  (*fn_style_fs)(void *, int, void *);
typedef void *(*fn_name)(int, void *);

static int screen_w(void) { return F(fn_i_v, RVA_Screen_get_width)(0); }
static int screen_h(void) { return F(fn_i_v, RVA_Screen_get_height)(0); }
static float unscaled_dt(void) { return F(fn_f_v, RVA_Time_get_unscaledDeltaTime)(0); }
static float realtime(void) { return F(fn_f_v, RVA_Time_get_realtimeSinceStartup)(0); }
static int alive(void *o) { return o && F(fn_b_p, RVA_Object_op_Implicit)(o, 0); }
static void *S(const char *s) { return il2cpp_string_new(s); }

// ---- settings ----
#define K0 160.0f   // degrees per screen width of perpendicular drag (slow drags)
#define A0 2.0f     // acceleration per (screen width / second)
#define M0 8.0f     // max acceleration multiplier
static float g_fine = 1.0f, g_flick = 1.0f;
static int g_tapfire = 0;

// ---- state ----
static int g_inited, g_host;
static void *cls_GameObject, *cls_Host;
static void *g_ball;               // PachinkoBall currently aiming (raw; cleared when it stops aiming)
static int g_open;
static int g_charsel, g_encirc;    // home menu navigated away (character select / encirclepedia)
static void *cls_PauseMenu;
static u32 g_es_handle;            // EventSystem disabled while the menu is open

static void *find_class(const char *ns, const char *name) {
    u64 n = 0;
    void **as = il2cpp_domain_get_assemblies(il2cpp_domain_get(), &n);
    for (u64 i = 0; i < n; i++) {
        void *k = il2cpp_class_from_name(il2cpp_assembly_get_image(as[i]), ns, name);
        if (k) return k;
    }
    return 0;
}
static void init_class(const char *ns, const char *name) {
    void *k = find_class(ns, name);
    if (k) il2cpp_runtime_class_init(k);
}

static void load_prefs(void) {
    g_fine = F(fn_getf, RVA_PlayerPrefs_GetFloat)(S("aimmod_fine"), 1.0f, 0);
    g_flick = F(fn_getf, RVA_PlayerPrefs_GetFloat)(S("aimmod_flick"), 1.0f, 0);
    g_tapfire = F(fn_geti, RVA_PlayerPrefs_GetInt)(S("aimmod_tapfire"), 0, 0);
    if (!(g_fine >= 0.1f && g_fine <= 10.0f)) g_fine = 1.0f;
    if (!(g_flick >= 0.0f && g_flick <= 10.0f)) g_flick = 1.0f;
}
static void save_prefs(void) {
    F(fn_setf, RVA_PlayerPrefs_SetFloat)(S("aimmod_fine"), g_fine, 0);
    F(fn_setf, RVA_PlayerPrefs_SetFloat)(S("aimmod_flick"), g_flick, 0);
    F(fn_seti, RVA_PlayerPrefs_SetInt)(S("aimmod_tapfire"), g_tapfire, 0);
    F(fn_v_p, RVA_PlayerPrefs_Save)(0, 0);
}

// ================= hooks =================

// Called every frame by RewiredStandaloneInputModule.Process (pre-hook).
void pgm_tick(void *self, void *mi) {
    if (!g_inited) {
        g_inited = 1;
        init_class("UnityEngine", "GUI");
        init_class("UnityEngine", "GUIStyle");
        init_class("UnityEngine", "GUIUtility");
        init_class("UnityEngine", "PlayerPrefs");
        init_class("UnityEngine.SceneManagement", "SceneManager");
        init_class("UnityEngine.EventSystems", "EventSystem");
        init_class("UnityEngine", "Object");
        cls_GameObject = find_class("UnityEngine", "GameObject");
        cls_Host = find_class("PixelCrushers", "SaveSystemTestMenu");
        cls_PauseMenu = find_class("", "PauseMenu");
        if (cls_PauseMenu) il2cpp_runtime_class_init(cls_PauseMenu);
        load_prefs();
    }
    if (!g_host && cls_GameObject && cls_Host) {
        g_host = 1;
        void *go = il2cpp_object_new(cls_GameObject);
        F(fn_ctor_s, RVA_GameObject_ctor_name)(go, S("AimModHost"), 0);
        F(fn_v_p, RVA_Object_DontDestroyOnLoad)(go, 0);
        F(fn_addc, RVA_GameObject_AddComponent)(go, il2cpp_type_get_object(il2cpp_class_get_type(cls_Host)), 0);
    }
    F(fn_v_p, STUB_Process)(self, mi);
}

// Swipe aiming (tail-called from MouseDraggedOnPlayfield's swipe branch).
void pgm_drag(void *ball, float dx, float dy) {
    float W = (float)screen_w(), dt = unscaled_dt();
    if (!(dt > 0.0f) || !(W > 0.0f)) return;
    float ax = *(float *)((u8 *)ball + 0xB8), ay = *(float *)((u8 *)ball + 0xBC);
    float cross = dy * ax - dx * ay;
    float v = __builtin_sqrtf(dx * dx + dy * dy) / W / dt;
    float A = A0 * g_flick, M = 1.0f + (M0 - 1.0f) * g_flick;
    float g = 1.0f + A * v;
    if (g > M) g = M;
    float angle = cross / W * K0 * g_fine * g;
    F(fn_rot, RVA_PachinkoBall_ApplyRotationToAimer)(ball, angle / dt, 0, 0);
}

// PachinkoBall.DoLateUpdate (pre-hook): remember the ball that is aiming, and since when.
static float g_ball_t;
void pgm_ball_update(void *ball, void *mi) {
    int st = *(int *)((u8 *)ball + 0x94);
    if (st == 1) {
        if (g_ball != ball) { g_ball = ball; g_ball_t = realtime(); }
    } else if (g_ball == ball) g_ball = 0;
    F(fn_v_p, STUB_DoLateUpdate)(ball, mi);
}

// ---- tap to fire ----
// A tap = press that reached the playfield detector (so not a real button), started on the right
// half of the screen, released within TAP_TIME and within TAP_MOVE * screen width of where it began.
// Any tiny aim change made by the wobble during the tap is undone before firing.
#define TAP_TIME 0.5f
#define TAP_MOVE 0.04f
#define TAP_AIM_SETTLE 0.15f   // ball must have been aiming this long before the press
typedef struct { float x, y; } V2;
typedef V2 (*fn_pos)(void *, void *);
static int g_down;
static float g_down_t;
static V2 g_down_pos, g_down_aim;
static void *g_down_ball;

void pgm_pdown(void *self, void *ev, void *mi) {
    g_down = 0;
    if (g_ball && realtime() - g_ball_t >= TAP_AIM_SETTLE) {
        g_down = 1;
        g_down_t = realtime();
        g_down_pos = F(fn_pos, RVA_PointerEventData_get_position)(ev, 0);
        g_down_ball = g_ball;
        g_down_aim.x = *(float *)((u8 *)g_ball + 0xB8);
        g_down_aim.y = *(float *)((u8 *)g_ball + 0xBC);
    }
    ((void (*)(void *, void *, void *))(B + STUB_PointerDown))(self, ev, mi);
}
void pgm_pdrag(void *self, void *ev, void *mi) {
    ((void (*)(void *, void *, void *))(B + STUB_Drag))(self, ev, mi);
}
void pgm_pup(void *self, void *ev, void *mi) {
    ((void (*)(void *, void *, void *))(B + STUB_PointerUp))(self, ev, mi);
    if (!g_down) return;
    g_down = 0;
    if (!g_tapfire || !g_ball || g_ball != g_down_ball || *(int *)((u8 *)g_ball + 0x94) != 1) return;
    float W = (float)screen_w();
    if (realtime() - g_down_t > TAP_TIME) return;
    if (g_down_pos.x < W * 0.5f) return;                          // right half only
    V2 up = F(fn_pos, RVA_PointerEventData_get_position)(ev, 0);
    float dx = up.x - g_down_pos.x, dy = up.y - g_down_pos.y, lim = W * TAP_MOVE;
    if (dx * dx + dy * dy > lim * lim) return;                    // that was a drag
    // undo any small rotation the wobble caused (small-angle asin)
    float cx = *(float *)((u8 *)g_ball + 0xB8), cy = *(float *)((u8 *)g_ball + 0xBC);
    float s = g_down_aim.x * cy - g_down_aim.y * cx;
    float deg = (s + s * s * s / 6.0f) * 57.29578f;
    float dt = unscaled_dt();
    if ((deg > 0.01f || deg < -0.01f) && dt > 0.0f)
        F(fn_rot, RVA_PachinkoBall_ApplyRotationToAimer)(g_ball, -deg / dt, 0, 0);
    F(fn_v_p, RVA_PachinkoBall_FireButtonPressed)(g_ball, 0);
}

// ConditionalFireButton.UpdateFireButtonVisibility (post-hook): with tap-to-fire on, the Fire button
// is deactivated (not just made invisible, so it can't swallow taps). End Shot mode still shows it.
void pgm_firevis(void *self, void *mi) {
    F(fn_v_p, STUB_FireVis)(self, mi);
    if (!g_tapfire) return;
    int hide = !*((u8 *)self + 0x28);
    void *btn = *(void **)((u8 *)self + 0x30);                    // PachinkoFireButton
    if (alive(btn)) {
        void *go = F(fn_p_v2, RVA_Component_get_gameObject)(btn, 0);
        if (alive(go)) F(fn_v_pb, RVA_GameObject_SetActive)(go, !hide, 0);
    }
    if (hide) {
        void *canvas = *(void **)((u8 *)self + 0x38);
        if (alive(canvas)) F(fn_v_pb, RVA_Behaviour_set_enabled)(canvas, 0, 0);
    }
}

// Home-menu navigation (pre-hooks)
typedef void (*fn_v_pp)(void *, void *);
void pgm_csel_in(void *s, void *mi)  { g_charsel = 1; F(fn_v_pp, STUB_CselIn)(s, mi); }
void pgm_csel_out(void *s, void *mi) { g_charsel = 0; F(fn_v_pp, STUB_CselOut)(s, mi); }
void pgm_enc_in(void *s, void *mi)   { g_encirc = 1;  F(fn_v_pp, STUB_EncIn)(s, mi); }
void pgm_enc_out(void *s, void *mi)  { g_encirc = 0;  F(fn_v_pp, STUB_EncOut)(s, mi); }

// ================= menu (IMGUI, drawn by the host component's OnGUI) =================
static int game_paused(void) {        // options panel open on the home screen
    if (!cls_PauseMenu) return 0;
    u8 *statics = *(u8 **)((u8 *)cls_PauseMenu + 0xB8);
    return statics && statics[0x8];
}
static int home_busy(void) {
    if (g_charsel || g_encirc || game_paused()) return 1;
    return F(fn_p_v2, RVA_GameObject_Find)(S("CreditsPopup"), 0) != 0;
}
static int str_eq(void *s, const char *c) {
    if (!s) return 0;
    int n = *(int *)((u8 *)s + 0x10);
    u16 *p = (u16 *)((u8 *)s + 0x14);
    for (int i = 0; i < n; i++) if (!c[i] || p[i] != (u16)c[i]) return 0;
    return c[n] == 0;
}
static int on_main_menu(void) {
    int h = F(fn_i_v, RVA_SceneManager_GetActiveScene)(0);
    void *name = F(fn_name, RVA_Scene_GetNameInternal)(h, 0);
    return str_eq(name, "MainMenu") || str_eq(name, "PostMainMenu");
}
static u8 button(float x, float y, float w, float h, const char *t) {
    Rect r = {x, y, w, h};
    return F(fn_btn, RVA_GUI_Button)(r, S(t), 0);
}
static void label(float x, float y, float w, float h, const char *t) {
    Rect r = {x, y, w, h};
    F(fn_lbl, RVA_GUI_Label)(r, S(t), 0);
}
static void box(float x, float y, float w, float h, const char *t) {
    Rect r = {x, y, w, h};
    F(fn_lbl, RVA_GUI_Box)(r, S(t), 0);
}
static void pct(char *out, float v) {           // "123%"
    int n = (int)(v * 100.0f + 0.5f), i = 0;
    char tmp[12];
    if (n <= 0) tmp[i++] = '0';
    while (n > 0) { tmp[i++] = (char)('0' + n % 10); n /= 10; }
    int j = 0;
    while (i) out[j++] = tmp[--i];
    out[j++] = '%'; out[j] = 0;
}
static void set_event_system(int enabled) {
    if (!enabled) {
        void *es = F(fn_p_v, RVA_EventSystem_get_current)(0);
        if (alive(es)) {
            g_es_handle = il2cpp_gchandle_new(es, 0);
            F(fn_v_pb, RVA_Behaviour_set_enabled)(es, 0, 0);
        }
    } else if (g_es_handle) {
        void *es = il2cpp_gchandle_get_target(g_es_handle);
        if (alive(es)) F(fn_v_pb, RVA_Behaviour_set_enabled)(es, 1, 0);
        il2cpp_gchandle_free(g_es_handle);
        g_es_handle = 0;
    }
}
static void close_menu(void) {
    if (!g_open) return;
    g_open = 0;
    save_prefs();
    set_event_system(1);
}

void pgm_ongui(void *self, void *mi) {
    if (!on_main_menu()) { close_menu(); g_charsel = g_encirc = 0; return; }
    float W = (float)screen_w(), H = (float)screen_h();
    int fs = (int)(H / 26.0f);
    void *skin = F(fn_p_v, RVA_GUI_get_skin)(0);
    if (skin) {
        F(fn_style_fs, RVA_GUIStyle_set_fontSize)(((void *(*)(void *, void *))(B + RVA_GUISkin_get_button))(skin, 0), fs, 0);
        F(fn_style_fs, RVA_GUIStyle_set_fontSize)(((void *(*)(void *, void *))(B + RVA_GUISkin_get_label))(skin, 0), fs, 0);
        F(fn_style_fs, RVA_GUIStyle_set_fontSize)(((void *(*)(void *, void *))(B + RVA_GUISkin_get_box))(skin, 0), fs, 0);
    }
    if (!g_open) {
        if (home_busy()) return;
        float bw = W * 0.13f, bh = H * 0.09f, m = H * 0.03f;
        if (button(W - bw - m, H - bh - m, bw, bh, "Mod")) {
            g_open = 1;
            set_event_system(0);
        }
        return;
    }
    float px = W * 0.18f, py = H * 0.10f, pw = W * 0.64f, ph = H * 0.80f;
    box(px, py, pw, ph, "Aim mod settings");
    float rh = ph / 6.0f, lx = px + pw * 0.05f, lw = pw * 0.45f;
    float bx = px + pw * 0.52f, bw = pw * 0.12f, vw = pw * 0.16f, bh = rh * 0.7f;
    char buf[16];

    float y = py + rh * 0.9f;
    label(lx, y, lw, bh, "Fine aim speed");
    if (button(bx, y, bw, bh, "-") && g_fine > 0.15f) g_fine -= 0.1f;
    pct(buf, g_fine); label(bx + bw + pw * 0.02f, y, vw, bh, buf);
    if (button(bx + bw + vw + pw * 0.03f, y, bw, bh, "+") && g_fine < 4.95f) g_fine += 0.1f;

    y += rh;
    label(lx, y, lw, bh, "Flick boost");
    if (button(bx, y, bw, bh, "-") && g_flick > 0.01f) g_flick -= 0.25f;
    if (g_flick < 0.0f) g_flick = 0.0f;
    pct(buf, g_flick); label(bx + bw + pw * 0.02f, y, vw, bh, buf);
    if (button(bx + bw + vw + pw * 0.03f, y, bw, bh, "+") && g_flick < 7.9f) g_flick += 0.25f;

    y += rh;
    label(lx, y, lw, bh, "Tap to fire");
    if (button(bx, y, bw * 2.0f + vw + pw * 0.03f, bh, g_tapfire ? "On" : "Off")) g_tapfire = !g_tapfire;

    y += rh * 1.3f;
    if (button(lx, y, pw * 0.4f, bh, "Reset defaults")) { g_fine = 1.0f; g_flick = 1.0f; g_tapfire = 0; }
    if (button(px + pw * 0.55f, y, pw * 0.4f, bh, "Close")) close_menu();
}

// ================= install =================
__attribute__((constructor)) static void pgm_install(void) {
    B = (u64)&il2cpp_init - RVA_il2cpp_init;
    u64 *slots = (u64 *)(B + SLOT_BASE);
    slots[SLOT_tick] = (u64)&pgm_tick;
    slots[SLOT_drag] = (u64)&pgm_drag;
    slots[SLOT_ball] = (u64)&pgm_ball_update;
    slots[SLOT_pdown] = (u64)&pgm_pdown;
    slots[SLOT_pdrag] = (u64)&pgm_pdrag;
    slots[SLOT_pup] = (u64)&pgm_pup;
    slots[SLOT_firevis] = (u64)&pgm_firevis;
    slots[SLOT_ongui] = (u64)&pgm_ongui;
    slots[SLOT_csel_in] = (u64)&pgm_csel_in;
    slots[SLOT_csel_out] = (u64)&pgm_csel_out;
    slots[SLOT_enc_in] = (u64)&pgm_enc_in;
    slots[SLOT_enc_out] = (u64)&pgm_enc_out;
}
