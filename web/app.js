(() => {
  const qs = new URLSearchParams(window.location.search);
  const urlToken = qs.get("token");
  if (urlToken) {
    localStorage.setItem("pulsedeck_token", urlToken);
  }
  let token = urlToken || localStorage.getItem("pulsedeck_token") || "";

  // Lucide SVG paths (reused from PhoneBox assets)
  const ICONS = {
    video: "m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5|M4 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-10a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z",
    mic: "M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v1a7 7 0 0 1-14 0v-1M12 18v4M8 22h8",
    "mic-off": "M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v1a7 7 0 0 1-14 0v-1M12 18v4M8 22h8|M3 3l18 18",
    play: "M6 3l14 9-14 9V3z",
    camera: "M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z|M9 13a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
    "volume-1": "M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z|M16 9a5 5 0 0 1 0 6",
    "volume-2": "M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z|M16 9a5 5 0 0 1 0 6|M19.364 18.364a9 9 0 0 0 0-12.728",
    "volume-x": "M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z|M22 9L16 15|M16 9L22 15",
    "skip-forward": "M5 4L15 12L5 20L5 4z|M19 5L19 19",
    "skip-back": "M19 20L9 12L19 4L19 20z|M5 19L5 5",
    radio: "M4.9 19.1C1 15.2 1 8.8 4.9 4.9|M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5|M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0|M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5|M19.1 4.9C23 8.8 23 15.1 19.1 19",
    "radio-tower": "M4.9 16.1C1 12.2 1 5.8 4.9 1.9|M7.8 4.7a6.14 6.14 0 0 0-.8 7.5|M10 9a2 2 0 1 0 4 0a2 2 0 1 0-4 0|M16.2 4.8c2 2 2.26 5.11.8 7.47|M19.1 1.9a9.96 9.96 0 0 1 0 14.1|M9.5 18h5|m8 22 4-11 4 11",
    headphones: "M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3",
    monitor: "M2 3h20v14H2zM8 21h8M12 17v4",
    globe: "M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0|M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20|M2 12h20",
    "chart-column": "M3 3v16a2 2 0 0 0 2 2h16|M18 17V9|M13 17V5|M8 17v-3",
    laptop: "M20 16V7a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v9m16 0H4m16 0 1.28 2.55a1 1 0 0 1-.9 1.45H3.62a1 1 0 0 1-.9-1.45L4 16",
    folder: "M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z",
    calculator: "M6 2h12a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2h-12a2 2 0 0 1-2-2v-16a2 2 0 0 1 2-2z|M8 6L16 6|M16 14L16 18|M16 10h.01|M12 10h.01|M8 10h.01|M12 14h.01|M8 14h.01|M12 18h.01|M8 18h.01",
    "scroll-text": "M15 12h-5|M15 8h-5|M19 17V5a2 2 0 0 0-2-2H4|M8 21h12a2 2 0 0 0 2-2v-1a1 1 0 0 0-1-1H11a1 1 0 0 0-1 1v1a2 2 0 1 1-4 0V5a2 2 0 1 0-4 0v2a1 1 0 0 0 1 1h3",
    "app-window": "M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-16a2 2 0 0 1-2-2v-12a2 2 0 0 1 2-2z|M10 4v4|M2 8h20|M6 4v4",
    lock: "M5 11h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-14a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2z|M7 11V7a5 5 0 0 1 10 0v4",
    "circle-x": "M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0|m15 9-6 6|m9 9 6 6",
    zap: "M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z",
    "arrow-left": "M19 12H5|M12 19l-7-7 7-7",
    "arrow-right": "M5 12h14|m12 5 7 7-7 7",
    "gamepad-2": "M6 11L10 11|M8 9L8 13|M15 12L15.01 12|M18 10L18.01 10|M17.32 5H6.68a4 4 0 0 0-3.978 3.59c-.006.052-.01.101-.017.152C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258-.007-.05-.011-.1-.017-.151A4 4 0 0 0 17.32 5z",
    music: "M9 18V5l12-2v13|M3 18a3 3 0 1 0 6 0a3 3 0 1 0-6 0|M15 16a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
    "message-square": "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z",
    tv: "M4 7h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2h-16a2 2 0 0 1-2-2v-11a2 2 0 0 1 2-2z|M17 2L12 7L7 2",
    flame: "M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z",
    star: "M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.123 2.123 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.123 2.123 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.122 2.122 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.122 2.122 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.122 2.122 0 0 0 1.597-1.16z",
  };

  const EMOJI_MAP = {
    "📹": "video", "🎙": "mic", "🎙️": "mic", "⏯": "play", "⏯️": "play",
    "📸": "camera", "🔊": "volume-2", "🔉": "volume-1", "🔇": "volume-x",
    "⏭": "skip-forward", "⏭️": "skip-forward", "⏮": "skip-back", "⏮️": "skip-back",
    "⏺": "radio", "⏺️": "radio", "📡": "radio-tower", "🎧": "headphones",
    "🖥": "monitor", "🖥️": "monitor", "🌐": "globe", "📊": "chart-column",
    "💻": "laptop", "📁": "folder", "🧮": "calculator", "📋": "scroll-text",
    "🪟": "app-window", "🔒": "lock", "❌": "circle-x", "⚡": "zap",
    "⬅": "arrow-left", "⬅️": "arrow-left", "➡": "arrow-right", "➡️": "arrow-right", "🎮": "gamepad-2", "🎵": "music",
    "💬": "message-square", "📺": "tv", "🔥": "flame", "⭐": "star",
  };

  function makeSvgIcon(name) {
    const raw = ICONS[name];
    if (!raw) return null;
    const paths = raw.split("|").map((d) => `<path d="${d}"/>`).join("");
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  }

  function renderIconHtml(btn) {
    if (btn.has_exe_icon) {
      return `<img src="/api/icons/${encodeURIComponent(btn.id)}.png" alt="" onerror="this.replaceWith(document.createTextNode('${escapeHtml(btn.icon || "⚡")}'))">`;
    }
    const clean = String(btn.icon || "⚡").replace(/\uFE0F/g, "").trim();
    const mapped = EMOJI_MAP[btn.icon] || EMOJI_MAP[clean];
    if (mapped) {
      return makeSvgIcon(mapped) || escapeHtml(btn.icon || "⚡");
    }
    return escapeHtml(btn.icon || "⚡");
  }

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  }

  const els = {
    connDot: document.getElementById("connDot"),
    connText: document.getElementById("connText"),
    hostName: document.getElementById("hostName"),
    clockHH: document.getElementById("clockHH"),
    clockColon: document.getElementById("clockColon"),
    clockMM: document.getElementById("clockMM"),
    clockSS: document.getElementById("clockSS"),
    clockDate: document.getElementById("clockDate"),
    gaugeCpu: document.getElementById("gaugeCpu"),
    gaugeRam: document.getElementById("gaugeRam"),
    gaugeDisk: document.getElementById("gaugeDisk"),
    gaugeVol: document.getElementById("gaugeVol"),
    subCpu: document.getElementById("subCpu"),
    subRam: document.getElementById("subRam"),
    subDisk: document.getElementById("subDisk"),
    subVol: document.getElementById("subVol"),
    netLabel: document.getElementById("netLabel"),
    mPrevBtn: document.getElementById("mPrevBtn"),
    mPlayBtn: document.getElementById("mPlayBtn"),
    mNextBtn: document.getElementById("mNextBtn"),
    mMuteBtn: document.getElementById("mMuteBtn"),
    volSlider: document.getElementById("volSlider"),
    volNum: document.getElementById("volNum"),
    dashQuickGrid: document.getElementById("dashQuickGrid"),
    dashboardView: document.getElementById("dashboardView"),
    deckView: document.getElementById("deckView"),
    webcamView: document.getElementById("webcamView"),
    deckGrid: document.getElementById("deckGrid"),
    pageNavItems: document.getElementById("pageNavItems"),
    navCamBtn: document.getElementById("navCamBtn"),
    installBtn: document.getElementById("installBtn"),
    camVideo: document.getElementById("camVideo"),
    camOverlay: document.getElementById("camOverlay"),
    camStatusText: document.getElementById("camStatusText"),
    camLiveBadge: document.getElementById("camLiveBadge"),
    startCamBigBtn: document.getElementById("startCamBigBtn"),
    toggleStreamBtn: document.getElementById("toggleStreamBtn"),
    flipCamBtn: document.getElementById("flipCamBtn"),
    torchBtn: document.getElementById("torchBtn"),
    pauseBtn: document.getElementById("pauseBtn"),
    mirrorBtn: document.getElementById("mirrorBtn"),
    resSelect: document.getElementById("resSelect"),
    fpsSelect: document.getElementById("fpsSelect"),
    zoomRange: document.getElementById("zoomRange"),
    zoomVal: document.getElementById("zoomVal"),
    captureCanvas: document.getElementById("captureCanvas"),
    tokenModal: document.getElementById("tokenModal"),
    tokenInput: document.getElementById("tokenInput"),
    tokenSaveBtn: document.getElementById("tokenSaveBtn"),
    navAiBtn: document.getElementById("navAiBtn"),
    navNotifyBtn: document.getElementById("navNotifyBtn"),
    aprBadge: document.getElementById("aprBadge"),
    aiModal: document.getElementById("aiModal"),
    aiCloseBtn: document.getElementById("aiCloseBtn"),
    aiPromptInput: document.getElementById("aiPromptInput"),
    aiSearchBtn: document.getElementById("aiSearchBtn"),
    aiPreviewBox: document.getElementById("aiPreviewBox"),
    aiIconBox: document.getElementById("aiIconBox"),
    aiMetaBadge: document.getElementById("aiMetaBadge"),
    aiCandSelect: document.getElementById("aiCandSelect"),
    aiEditLabel: document.getElementById("aiEditLabel"),
    aiEditSub: document.getElementById("aiEditSub"),
    aiEditType: document.getElementById("aiEditType"),
    aiEditColor: document.getElementById("aiEditColor"),
    aiEditValue: document.getElementById("aiEditValue"),
    aiEditIconPath: document.getElementById("aiEditIconPath"),
    aiEditPage: document.getElementById("aiEditPage"),
    aiSaveBtn: document.getElementById("aiSaveBtn"),
    approvalModal: document.getElementById("approvalModal"),
    aprSource: document.getElementById("aprSource"),
    aprDismissBtn: document.getElementById("aprDismissBtn"),
    aprTitle: document.getElementById("aprTitle"),
    aprMessage: document.getElementById("aprMessage"),
    aprNoteInput: document.getElementById("aprNoteInput"),
    aprDenyBtn: document.getElementById("aprDenyBtn"),
    aprConfirmBtn: document.getElementById("aprConfirmBtn"),
    toast: document.getElementById("toast"),
    dashClockSection: document.getElementById("dashClockSection"),
    dashGaugesSection: document.getElementById("dashGaugesSection"),
    spotifyCard: document.getElementById("spotifyCard"),
    spotAutoBadge: document.getElementById("spotAutoBadge"),
    spotStateText: document.getElementById("spotStateText"),
    spotTrack: document.getElementById("spotTrack"),
    spotArtist: document.getElementById("spotArtist"),
    spotPrevBtn: document.getElementById("spotPrevBtn"),
    spotPlayBtn: document.getElementById("spotPlayBtn"),
    spotNextBtn: document.getElementById("spotNextBtn"),
    spotMuteBtn: document.getElementById("spotMuteBtn"),
    spotVolSlider: document.getElementById("spotVolSlider"),
    spotVolNum: document.getElementById("spotVolNum"),
    gameView: document.getElementById("gameView"),
    navGameBtn: document.getElementById("navGameBtn"),
    gameGenreBadge: document.getElementById("gameGenreBadge"),
    gameTitle: document.getElementById("gameTitle"),
    gameMeta: document.getElementById("gameMeta"),
    gameSourceBadge: document.getElementById("gameSourceBadge"),
    gameCpuVal: document.getElementById("gameCpuVal"),
    gameRamVal: document.getElementById("gameRamVal"),
    gameSessionVal: document.getElementById("gameSessionVal"),
    gameSummary: document.getElementById("gameSummary"),
    gameHardware: document.getElementById("gameHardware"),
    applyGameSetupBtn: document.getElementById("applyGameSetupBtn"),
    gameSettingsList: document.getElementById("gameSettingsList"),
    gameTipsList: document.getElementById("gameTipsList"),
    aiGuideBox: document.getElementById("aiGuideBox"),
    aiGuideTitle: document.getElementById("aiGuideTitle"),
    aiGuideSteps: document.getElementById("aiGuideSteps"),
    navSettingsBtn: document.getElementById("navSettingsBtn"),
    settingsModal: document.getElementById("settingsModal"),
    settingsCloseBtn: document.getElementById("settingsCloseBtn"),
    prefThemeSelect: document.getElementById("prefThemeSelect"),
    prefAccentInput: document.getElementById("prefAccentInput"),
    prefCardStyleSelect: document.getElementById("prefCardStyleSelect"),
    prefCompactToggle: document.getElementById("prefCompactToggle"),
    prefClockToggle: document.getElementById("prefClockToggle"),
    prefGaugesToggle: document.getElementById("prefGaugesToggle"),
    prefSpotifyToggle: document.getElementById("prefSpotifyToggle"),
    prefQuickDeckToggle: document.getElementById("prefQuickDeckToggle"),
    prefSpotifyAutoMuteToggle: document.getElementById("prefSpotifyAutoMuteToggle"),
    prefGameAutoPageToggle: document.getElementById("prefGameAutoPageToggle"),
    prefKeepScreenToggle: document.getElementById("prefKeepScreenToggle"),
    prefHapticsToggle: document.getElementById("prefHapticsToggle"),
    prefNotifyToggle: document.getElementById("prefNotifyToggle"),
    prefSaveBtn: document.getElementById("prefSaveBtn"),
    tabletModeBadge: document.getElementById("tabletModeBadge"),
    spotLyricsBtn: document.getElementById("spotLyricsBtn"),
    spotMiniLyric: document.getElementById("spotMiniLyric"),
    tabletLyricsCard: document.getElementById("tabletLyricsCard"),
    tabLyricTime: document.getElementById("tabLyricTime"),
    tabletLyricsFeed: document.getElementById("tabletLyricsFeed"),
    screenView: document.getElementById("screenView"),
    screenToolbar: document.getElementById("screenToolbar"),
    screenStatusPill: document.getElementById("screenStatusPill"),
    screenMonitorSelect: document.getElementById("screenMonitorSelect"),
    screenResSelect: document.getElementById("screenResSelect"),
    screenFpsSelect: document.getElementById("screenFpsSelect"),
    screenTouchBtn: document.getElementById("screenTouchBtn"),
    screenRightClickBtn: document.getElementById("screenRightClickBtn"),
    screenTextBtn: document.getElementById("screenTextBtn"),
    screenSetupBtn: document.getElementById("screenSetupBtn"),
    screenRefreshBtn: document.getElementById("screenRefreshBtn"),
    screenFullBtn: document.getElementById("screenFullBtn"),
    screenStage: document.getElementById("screenStage"),
    screenCanvas: document.getElementById("screenCanvas"),
    screenWaitBanner: document.getElementById("screenWaitBanner"),
    screenExtendHint: document.getElementById("screenExtendHint"),
    screenExtendNowBtn: document.getElementById("screenExtendNowBtn"),
    screenHintDismissBtn: document.getElementById("screenHintDismissBtn"),
    screenExitFullBtn: document.getElementById("screenExitFullBtn"),
    navLyricsBtn: document.getElementById("navLyricsBtn"),
    navScreenBtn: document.getElementById("navScreenBtn"),
    lyricsModal: document.getElementById("lyricsModal"),
    lyricsCloseBtn: document.getElementById("lyricsCloseBtn"),
    lyricsTrackTitle: document.getElementById("lyricsTrackTitle"),
    lyricsTrackArtist: document.getElementById("lyricsTrackArtist"),
    lyricsTimeBadge: document.getElementById("lyricsTimeBadge"),
    lyricsProgressBar: document.getElementById("lyricsProgressBar"),
    lyricsModalFeed: document.getElementById("lyricsModalFeed"),
    lyricEarlierBtn: document.getElementById("lyricEarlierBtn"),
    lyricOffsetPill: document.getElementById("lyricOffsetPill"),
    lyricLaterBtn: document.getElementById("lyricLaterBtn"),
    tabLyricEarlierBtn: document.getElementById("tabLyricEarlierBtn"),
    tabLyricOffsetPill: document.getElementById("tabLyricOffsetPill"),
    tabLyricLaterBtn: document.getElementById("tabLyricLaterBtn"),
    prefDeviceLayoutSelect: document.getElementById("prefDeviceLayoutSelect"),
    prefLyricsToggle: document.getElementById("prefLyricsToggle"),
  };

  // Media transport SVG icons (PhoneBox style)
  els.mPrevBtn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg>`;
  els.mPlayBtn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>`;
  els.mNextBtn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg>`;
  els.mMuteBtn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M4 9v6h4l5 4V5L8 9zm11.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4z"/></svg>`;

  let ws = null;
  let camWs = null;
  let hostHttpPort = 8444;
  let pages = [];
  let activeNav = "dashboard"; // "dashboard" | page.id | "webcam"
  let camSettings = {
    facing: "environment",
    resolution: "720p",
    fps: 30,
    zoom: 1.0,
    torch: false,
    mirror: false,
    paused: false,
  };
  let mediaStream = null;
  let streaming = false;
  let streamTimer = null;
  let vfcId = null;
  let frameEncoding = false;
  let autoScale = 1.0;
  let jpegQuality = 0.60;
  let slowStreak = 0;
  let fastStreak = 0;
  let camWorker = null;
  let wakeLock = null;
  let deferredInstall = null;
  let volDragging = false;
  let spotVolDragging = false;
  let camSwitchLock = false;
  let aiCandidates = [];
  let aiDraftIcon = "⚡";
  let pendingApprovals = [];
  let activeApproval = null;
  let lastGame = { active: false };
  let wasGameActive = false;
  let preferences = {
    theme_mode: "dark",
    accent_color: "#2dd4bf",
    card_style: "glass",
    device_layout: "auto",
    compact_mode: false,
    show_clock: true,
    show_gauges: true,
    show_spotify_widget: true,
    show_lyrics: true,
    show_quick_deck: true,
    haptic_feedback: true,
    keep_screen_on: true,
    spotify_auto_mute: true,
    game_hud_auto_page: true,
    notify_on_task_done: true,
  };
  let isTabletMode = false;
  let lastSpot = {};
  let savedLyricOffset = Number(localStorage.getItem("pulsedeck_lyric_offset"));
  if (!Number.isFinite(savedLyricOffset)) savedLyricOffset = 0.4;
  let lyricsState = {
    key: "",
    loading: false,
    synced: false,
    lines: [],
    plain: "",
    basePos: 0,
    dur: 0,
    updatedAtMs: 0,
    isPlaying: false,
    lastActiveLine: -1,
    offsetSec: savedLyricOffset,
  };
  let screenWs = null;
  let screenTouchEnabled = true;
  let screenFullscreen = false;
  let screenImageSize = { w: 1920, h: 1080 };
  let screenDrawing = false;
  let screenHintDismissed = false;
  let screenReconnectTimer = null;

  function detectTabletDevice() {
    const mode = preferences.device_layout || "auto";
    if (mode === "tablet") return true;
    if (mode === "phone") return false;
    if (window.PulseDeckAndroid && window.PulseDeckAndroid.isTabletDevice && window.PulseDeckAndroid.isTabletDevice()) {
      return true;
    }
    const minSide = Math.min(window.innerWidth, window.innerHeight);
    const maxSide = Math.max(window.innerWidth, window.innerHeight);
    const uaTablet = /iPad|Tablet|PlayBook|Silk/i.test(navigator.userAgent) || (/Android/i.test(navigator.userAgent) && !/Mobile/i.test(navigator.userAgent));
    return uaTablet || (minSide >= 560 && maxSide >= 820);
  }

  function updateDeviceMode() {
    const next = detectTabletDevice();
    const changed = next !== isTabletMode;
    isTabletMode = next;
    document.body.classList.toggle("is-tablet", isTabletMode);
    if (els.tabletModeBadge) els.tabletModeBadge.classList.toggle("hidden", !isTabletMode);
    if (changed && pages.length) renderCurrentDeck();
  }
  window.addEventListener("resize", updateDeviceMode);

  function vibrateMs(ms) {
    if (!preferences.haptic_feedback) return;
    if (window.PulseDeckAndroid && window.PulseDeckAndroid.vibrate) {
      window.PulseDeckAndroid.vibrate(ms);
    } else if (navigator.vibrate) {
      navigator.vibrate(ms);
    }
  }

  function hexToRgbTuple(hex) {
    const clean = String(hex || "").replace("#", "");
    if (!/^[0-9a-fA-F]{6}$/.test(clean)) return "45, 212, 191";
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `${r}, ${g}, ${b}`;
  }

  function applyPreferences(prefs) {
    if (!prefs || typeof prefs !== "object") return;
    preferences = { ...preferences, ...prefs };
    document.body.dataset.theme = preferences.theme_mode || "dark";
    document.body.dataset.cardStyle = preferences.card_style || "glass";
    document.body.classList.toggle("compact", !!preferences.compact_mode);
    document.documentElement.style.setProperty("--ambient", hexToRgbTuple(preferences.accent_color));
    if (els.dashClockSection) els.dashClockSection.classList.toggle("hidden", preferences.show_clock === false);
    if (els.dashGaugesSection) els.dashGaugesSection.classList.toggle("hidden", preferences.show_gauges === false);
    if (els.spotifyCard) els.spotifyCard.classList.toggle("hidden", preferences.show_spotify_widget === false);
    if (els.tabletLyricsCard) els.tabletLyricsCard.classList.toggle("hidden", preferences.show_lyrics === false);
    if (els.dashQuickGrid) els.dashQuickGrid.classList.toggle("hidden", preferences.show_quick_deck === false);
    updateDeviceMode();

    if (window.PulseDeckAndroid) {
      if (window.PulseDeckAndroid.setKeepScreenOn) {
        window.PulseDeckAndroid.setKeepScreenOn(!!preferences.keep_screen_on);
      }
      if (window.PulseDeckAndroid.setStatusColor) {
        const bgMap = { light: "#eef2f6", midnight: "#0b1120", cyber: "#090414", emerald: "#04130f", oled: "#000000", dark: "#06080b" };
        window.PulseDeckAndroid.setStatusColor(bgMap[preferences.theme_mode] || "#06080b");
      }
    }
    populatePreferencesModal();
  }

  function populatePreferencesModal() {
    if (!els.prefThemeSelect) return;
    els.prefThemeSelect.value = preferences.theme_mode || "dark";
    els.prefAccentInput.value = /^#[0-9a-fA-F]{6}$/.test(preferences.accent_color || "") ? preferences.accent_color : "#2dd4bf";
    els.prefCardStyleSelect.value = preferences.card_style || "glass";
    if (els.prefDeviceLayoutSelect) els.prefDeviceLayoutSelect.value = preferences.device_layout || "auto";
    els.prefCompactToggle.checked = !!preferences.compact_mode;
    els.prefClockToggle.checked = preferences.show_clock !== false;
    els.prefGaugesToggle.checked = preferences.show_gauges !== false;
    els.prefSpotifyToggle.checked = preferences.show_spotify_widget !== false;
    if (els.prefLyricsToggle) els.prefLyricsToggle.checked = preferences.show_lyrics !== false;
    els.prefQuickDeckToggle.checked = preferences.show_quick_deck !== false;
    els.prefSpotifyAutoMuteToggle.checked = preferences.spotify_auto_mute !== false;
    els.prefGameAutoPageToggle.checked = preferences.game_hud_auto_page !== false;
    els.prefKeepScreenToggle.checked = preferences.keep_screen_on !== false;
    els.prefHapticsToggle.checked = preferences.haptic_feedback !== false;
    els.prefNotifyToggle.checked = preferences.notify_on_task_done !== false;
  }

  const RES_MAP = {
    "480p": { width: 854, height: 480 },
    "720p": { width: 1280, height: 720 },
    "1080p": { width: 1920, height: 1080 },
  };

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstall = e;
    els.installBtn.classList.remove("hidden");
  });

  els.installBtn.onclick = async () => {
    if (!deferredInstall) return;
    deferredInstall.prompt();
    await deferredInstall.userChoice;
    deferredInstall = null;
    els.installBtn.classList.add("hidden");
  };

  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => els.toast.classList.add("hidden"), 2200);
  }

  // Live Clock Tick
  function updateClock() {
    const now = new Date();
    els.clockHH.textContent = String(now.getHours()).padStart(2, "0");
    els.clockMM.textContent = String(now.getMinutes()).padStart(2, "0");
    els.clockSS.textContent = String(now.getSeconds()).padStart(2, "0");
    els.clockColon.classList.toggle("dim", now.getSeconds() % 2 === 1);
    els.clockDate.textContent = now.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
  }
  updateClock();
  setInterval(updateClock, 1000);

  function setGauge(el, pct, text, unit = "%") {
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    const r = 41;
    const c = 2 * Math.PI * r;
    const off = c * (1 - clamped / 100);
    el.innerHTML = `<svg viewBox="0 0 100 100"><circle class="bg" cx="50" cy="50" r="${r}"/><circle class="fg" cx="50" cy="50" r="${r}" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"/></svg><div class="g-val">${escapeHtml(text)}${unit ? `<small>${unit}</small>` : ""}</div>`;
  }

  function updateTelemetry(t) {
    if (!t) return;
    if (t.hostname) els.hostName.textContent = t.hostname;
    setGauge(els.gaugeCpu, t.cpu_percent, Math.round(t.cpu_percent ?? 0), "%");
    els.subCpu.textContent = t.cpu_freq_ghz ? `${t.cpu_freq_ghz} GHz` : "Prozessor";

    setGauge(els.gaugeRam, t.ram_percent, t.ram_used_gb ?? "--", "GB");
    els.subRam.textContent = t.ram_total_gb ? `/ ${t.ram_total_gb} GB` : `${t.ram_percent ?? 0}%`;

    setGauge(els.gaugeDisk, t.disk_percent, Math.round(t.disk_percent ?? 0), "%");
    els.subDisk.textContent = t.disk_free_gb != null ? `${t.disk_free_gb} GB frei` : "C:\\";

    const vol = t.volume_percent != null ? t.volume_percent : 0;
    setGauge(els.gaugeVol, vol, t.volume_muted ? "🔇" : vol, t.volume_muted ? "" : "%");
    els.subVol.textContent = t.volume_muted ? "Stumm" : "Master";
    if (!volDragging && t.volume_percent != null) {
      els.volSlider.value = String(vol);
      els.volNum.textContent = String(vol);
    }
    els.netLabel.textContent = `↑ ${t.net_up_kbps ?? 0} / ↓ ${t.net_down_kbps ?? 0} kbps`;
    if (t.spotify) updateSpotifyUi(t.spotify);
    if (t.game) updateGameHud(t.game);
  }

  function updateSpotifyUi(spot) {
    if (!els.spotifyCard || !spot) return;
    const running = !!spot.running;
    const playing = !!spot.is_playing;
    const isAd = !!spot.is_ad;
    els.spotTrack.textContent = isAd
      ? "🔇 Werbung stummgeschaltet"
      : (spot.track || (running ? "Spotify pausiert / Leerlauf" : "Spotify nicht gestartet"));
    els.spotArtist.textContent = isAd
      ? `Erkannt: ${spot.track || "Advertisement"}`
      : (spot.artist || (running ? "Play drücken zum Fortsetzen" : "Spotify auf PC starten"));
    els.spotStateText.textContent = isAd
      ? "🔇 Werbung"
      : (playing ? "▶ Läuft" : (running ? "⏸ Pausiert" : "Aus"));
    els.spotPlayBtn.textContent = playing ? "⏸" : "▶";
    els.spotMuteBtn.textContent = spot.muted ? "🔇" : "🔊";

    if (spot.auto_muted) {
      els.spotAutoBadge.textContent = spot.mute_reason === "ad" ? "Werbung Gemutet 🔇" : "Pause Gemutet 🔇";
      els.spotAutoBadge.classList.add("muted-auto");
    } else if (preferences.spotify_auto_mute !== false) {
      els.spotAutoBadge.textContent = "Ad & Pause Mute AN";
      els.spotAutoBadge.classList.remove("muted-auto");
    } else {
      els.spotAutoBadge.textContent = "Auto-Mute AUS";
      els.spotAutoBadge.classList.remove("muted-auto");
    }

    if (!spotVolDragging && spot.volume_percent != null) {
      els.spotVolSlider.value = String(spot.volume_percent);
      els.spotVolNum.textContent = String(spot.volume_percent);
    }

    lastSpot = spot;
    const incomingPos = Number(spot.position_sec) || 0;
    const incomingPlaying = !!spot.is_playing && !spot.is_ad;
    const newKey = spot.lyrics_key || "";
    const curLocal = lyricsState.isPlaying && lyricsState.updatedAtMs
      ? lyricsState.basePos + (Date.now() - lyricsState.updatedAtMs) / 1000
      : lyricsState.basePos;

    if (
      newKey &&
      newKey === lyricsState.key &&
      incomingPlaying &&
      lyricsState.isPlaying &&
      Math.abs(incomingPos - curLocal) < 0.75
    ) {
      // Gently blend small SMTC drift so lyrics never snap backwards behind audio
      lyricsState.basePos = curLocal * 0.65 + incomingPos * 0.35;
    } else {
      lyricsState.basePos = incomingPos;
    }
    lyricsState.dur = Number(spot.duration_sec) || 0;
    lyricsState.updatedAtMs = Date.now();
    lyricsState.isPlaying = incomingPlaying;
    if (els.lyricsTrackTitle) els.lyricsTrackTitle.textContent = spot.is_ad ? "🔇 Spotify Werbung" : (`🎤 ${spot.title || spot.track || "Live-Lyrics"}`);
    if (els.lyricsTrackArtist) els.lyricsTrackArtist.textContent = spot.artist || "Spotify";

    if (newKey && newKey !== lyricsState.key && preferences.show_lyrics !== false) {
      fetchLyricsForTrack(spot.artist || "", spot.title || "", lyricsState.dur, newKey);
    } else if (!newKey && lyricsState.key) {
      lyricsState.key = "";
      lyricsState.lines = [];
      lyricsState.synced = false;
      renderLyricsContainers();
    }
  }

  function formatClockSec(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  async function fetchLyricsForTrack(artist, title, durationSec, key) {
    lyricsState.key = key;
    lyricsState.loading = true;
    lyricsState.lastActiveLine = -1;
    renderLyricsContainers('<div class="lyric-empty">⏳ Lade synchrone Live-Lyrics…</div>');
    try {
      const tq = token ? `&token=${encodeURIComponent(token)}` : "";
      const url = `/api/spotify/lyrics?artist=${encodeURIComponent(artist)}&title=${encodeURIComponent(title)}&duration=${encodeURIComponent(durationSec || 0)}${tq}`;
      const resp = await fetch(url);
      const data = await resp.json();
      if (lyricsState.key !== key) return;
      lyricsState.loading = false;
      lyricsState.synced = !!data.synced;
      lyricsState.lines = Array.isArray(data.lines) ? data.lines : [];
      lyricsState.plain = data.plain || "";
      renderLyricsContainers();
      tickLyricsHighlight();
    } catch {
      if (lyricsState.key !== key) return;
      lyricsState.loading = false;
      lyricsState.synced = false;
      lyricsState.lines = [];
      renderLyricsContainers('<div class="lyric-empty">Keine Verbindung zum Lyrics-Service.</div>');
    }
  }

  function buildLyricsHtml(feedId) {
    if (!lyricsState.lines.length) {
      return '<div class="lyric-empty">Keine synchronisierten Lyrics für diesen Titel gefunden.</div>';
    }
    return lyricsState.lines.map((ln, idx) => {
      if (Array.isArray(ln.words) && ln.words.length) {
        const wordsHtml = ln.words
          .map((w, wi) => `<span class="lyric-word" data-wi="${wi}">${escapeHtml(w.text)}</span>`)
          .join(" ");
        return `<div class="lyric-line" data-feed="${feedId}" data-li="${idx}">${wordsHtml}</div>`;
      }
      return `<div class="lyric-line" data-feed="${feedId}" data-li="${idx}">${escapeHtml(ln.text)}</div>`;
    }).join("");
  }

  function renderLyricsContainers(overrideHtml) {
    if (els.tabletLyricsFeed) {
      els.tabletLyricsFeed.innerHTML = overrideHtml || buildLyricsHtml("tab");
    }
    if (els.lyricsModalFeed) {
      els.lyricsModalFeed.innerHTML = overrideHtml || buildLyricsHtml("modal");
    }
    if (els.spotMiniLyric) {
      const showMini = !!lastSpot.running && !lastSpot.is_ad && preferences.show_lyrics !== false;
      els.spotMiniLyric.classList.toggle("hidden", !showMini);
    }
  }

  function refreshOffsetPills() {
    const v = Number(lyricsState.offsetSec || 0);
    const lbl = `${v >= 0 ? "+" : ""}${v.toFixed(1)}s`;
    if (els.lyricOffsetPill) els.lyricOffsetPill.textContent = lbl;
    if (els.tabLyricOffsetPill) els.tabLyricOffsetPill.textContent = lbl;
  }
  function nudgeLyricOffset(delta) {
    lyricsState.offsetSec = Math.max(-3.0, Math.min(3.0, Math.round(((lyricsState.offsetSec || 0) + delta) * 10) / 10));
    localStorage.setItem("pulsedeck_lyric_offset", String(lyricsState.offsetSec));
    refreshOffsetPills();
    tickLyricsHighlight();
  }
  refreshOffsetPills();
  if (els.lyricEarlierBtn) els.lyricEarlierBtn.onclick = () => nudgeLyricOffset(0.2);
  if (els.lyricLaterBtn) els.lyricLaterBtn.onclick = () => nudgeLyricOffset(-0.2);
  if (els.tabLyricEarlierBtn) els.tabLyricEarlierBtn.onclick = () => nudgeLyricOffset(0.2);
  if (els.tabLyricLaterBtn) els.tabLyricLaterBtn.onclick = () => nudgeLyricOffset(-0.2);

  function tickLyricsHighlight() {
    if (!lastSpot.running || preferences.show_lyrics === false) return;
    let rawPos = lyricsState.basePos;
    if (lyricsState.isPlaying && lyricsState.updatedAtMs) {
      rawPos += (Date.now() - lyricsState.updatedAtMs) / 1000;
    }
    let curPos = rawPos + (Number(lyricsState.offsetSec) || 0);
    if (lyricsState.dur > 0) curPos = Math.min(lyricsState.dur, curPos);
    curPos = Math.max(0, curPos);

    const timeLabel = `${formatClockSec(curPos)} / ${formatClockSec(lyricsState.dur)}`;
    if (els.tabLyricTime) els.tabLyricTime.textContent = timeLabel;
    if (els.lyricsTimeBadge) els.lyricsTimeBadge.textContent = timeLabel;
    if (els.lyricsProgressBar) {
      const pct = lyricsState.dur > 0 ? Math.min(100, (curPos / lyricsState.dur) * 100) : 0;
      els.lyricsProgressBar.style.width = `${pct.toFixed(1)}%`;
    }

    if (!lyricsState.synced || !lyricsState.lines.length) return;

    let activeIdx = -1;
    for (let i = 0; i < lyricsState.lines.length; i++) {
      if (curPos >= lyricsState.lines[i].time) activeIdx = i;
      else break;
    }

    if (els.spotMiniLyric) {
      if (activeIdx >= 0 && lyricsState.lines[activeIdx]) {
        els.spotMiniLyric.textContent = `🎤 ${lyricsState.lines[activeIdx].text}`;
      } else {
        els.spotMiniLyric.textContent = "♪ Intro… (Tippe für Live-Lyrics)";
      }
    }

    const activeChanged = activeIdx !== lyricsState.lastActiveLine;
    lyricsState.lastActiveLine = activeIdx;

    for (const container of [els.tabletLyricsFeed, els.lyricsModalFeed]) {
      if (!container) continue;
      const isVisible = container.offsetParent !== null;
      if (!isVisible) continue;
      const lineEls = container.querySelectorAll(".lyric-line");
      for (let i = 0; i < lineEls.length; i++) {
        const el = lineEls[i];
        el.classList.toggle("past", i < activeIdx);
        el.classList.toggle("active", i === activeIdx);
        if (i === activeIdx) {
          if (activeChanged) {
            el.scrollIntoView({ behavior: "smooth", block: "center" });
          }
          const words = lyricsState.lines[i].words || [];
          const wEls = el.querySelectorAll(".lyric-word");
          for (let wi = 0; wi < wEls.length && wi < words.length; wi++) {
            const wObj = words[wi];
            const isCurrent = curPos >= wObj.start && curPos <= wObj.end;
            const isSung = curPos >= wObj.start;
            wEls[wi].classList.toggle("current", isCurrent);
            wEls[wi].classList.toggle("sung", isSung);
          }
        }
      }
    }
  }
  setInterval(tickLyricsHighlight, 90);

  function formatDurationSec(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const m = Math.floor(s / 60);
    const h = Math.floor(m / 60);
    return h > 0 ? `${h}h ${m % 60}m` : `${m}m`;
  }

  function updateGameHud(game) {
    const active = !!(game && game.active);
    lastGame = game || { active: false };
    els.navGameBtn.classList.toggle("hidden", !active);

    if (!active) {
      wasGameActive = false;
      if (activeNav === "game") {
        switchNav("dashboard");
      }
      return;
    }

    els.navGameBtn.textContent = `🎮 ${game.name || "Spiel"}`;
    els.navGameBtn.classList.toggle("active", activeNav === "game");
    els.gameGenreBadge.textContent = `🎮 ${String(game.genre || "SPIEL").toUpperCase()}`;
    els.gameTitle.textContent = game.name || "Aktives Spiel";
    const where = game.in_foreground ? "Vordergrund" : (game.in_taskbar ? "Taskleiste" : "Prozess");
    els.gameMeta.textContent = `${game.exe || ""} · ${where} (${game.source || "Monitor"})`;
    els.gameSourceBadge.textContent = game.simulated ? "DEMO-TEST" : "LIVE";
    els.gameCpuVal.textContent = `${Math.round(game.cpu_percent || 0)}%`;
    els.gameRamVal.textContent = `${Math.round(game.ram_mb || 0)} MB`;
    els.gameSessionVal.textContent = formatDurationSec(game.session_sec || 0);
    els.gameSummary.textContent = game.summary || "";

    const hw = game.hardware || {};
    const hwRes = hw.display_w && hw.display_h ? `${hw.display_w}×${hw.display_h}@${hw.display_hz || 60}Hz` : (hw.resolution || "");
    const hwBits = [hw.cpu, hw.gpu, hw.ram_gb ? `${hw.ram_gb} GB RAM` : "", hwRes].filter(Boolean);
    els.gameHardware.textContent = hwBits.length ? `Dein PC: ${hwBits.join(" · ")}` : "";

    els.gameSettingsList.innerHTML = "";
    const rawSettings = game.settings;
    const entries = Array.isArray(rawSettings)
      ? rawSettings.map((item) => [item && (item.name || item.key || ""), item && (item.value || "")])
      : Object.entries(rawSettings || {});
    for (const [k, v] of entries) {
      const row = document.createElement("div");
      row.className = "gs-row";
      row.innerHTML = `<span>${escapeHtml(k)}</span><span class="gs-val">${escapeHtml(v)}</span>`;
      els.gameSettingsList.appendChild(row);
    }

    els.gameTipsList.innerHTML = "";
    for (const tip of game.tips || []) {
      const li = document.createElement("li");
      li.textContent = tip;
      els.gameTipsList.appendChild(li);
    }

    if (!wasGameActive && preferences.game_hud_auto_page !== false && activeNav === "dashboard") {
      showToast(`🎮 ${game.name} erkannt — dynamische Spiel-Seite aktiv!`);
      switchNav("game");
    }
    wasGameActive = true;
  }

  function sendJson(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(obj));
    }
  }

  async function fetchInitialConfig() {
    try {
      const tParam = token ? `?token=${encodeURIComponent(token)}` : "";
      const resp = await fetch(`/api/config${tParam}`);
      if (resp.status === 401) {
        els.tokenModal.classList.remove("hidden");
        return;
      }
      if (!resp.ok) return;
      const data = await resp.json();
      els.tokenModal.classList.add("hidden");
      if (data.http_port) hostHttpPort = Number(data.http_port) || 8444;
      pages = data.pages || [];
      if (data.preferences) applyPreferences(data.preferences);
      if (data.webcam) applyCamSettings(data.webcam, false);
      if (data.telemetry) updateTelemetry(data.telemetry);
      if (Array.isArray(data.approvals)) {
        pendingApprovals = data.approvals.filter((a) => a.status === "pending");
        renderApprovalBadge();
        if (pendingApprovals.length && !activeApproval) showNextApproval();
      }
      renderPageBar();
      renderCurrentDeck();
    } catch {}
  }

  function connectWs() {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const tParam = token ? `?token=${encodeURIComponent(token)}` : "";
    ws = new WebSocket(`${proto}://${window.location.host}/ws${tParam}`);

    ws.onopen = () => {
      els.connDot.className = "dot on";
      els.connText.textContent = "Verbunden";
      els.tokenModal.classList.add("hidden");
    };

    ws.onclose = () => {
      els.connDot.className = "dot off";
      els.connText.textContent = "Getrennt";
      fetchInitialConfig();
      setTimeout(connectWs, 1800);
    };

    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") return;
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }

      if (msg.type === "init" || msg.type === "config_update") {
        if (msg.http_port) hostHttpPort = Number(msg.http_port) || 8444;
        pages = msg.pages || [];
        if (msg.preferences) applyPreferences(msg.preferences);
        if (msg.webcam) applyCamSettings(msg.webcam, false);
        if (msg.telemetry) updateTelemetry(msg.telemetry);
        if (Array.isArray(msg.pending_approvals)) {
          pendingApprovals = msg.pending_approvals.filter((a) => a.status === "pending");
          renderApprovalBadge();
          if (pendingApprovals.length && !activeApproval) showNextApproval();
        }
        renderPageBar();
        renderCurrentDeck();
      } else if (msg.type === "telemetry") {
        updateTelemetry(msg.telemetry);
      } else if (msg.type === "approval_request" && msg.approval) {
        enqueueApproval(msg.approval);
      } else if (msg.type === "approval_resolved" && msg.approval) {
        pendingApprovals = pendingApprovals.filter((a) => a.id !== msg.approval.id);
        renderApprovalBadge();
        if (activeApproval && activeApproval.id === msg.approval.id) {
          els.approvalModal.classList.add("hidden");
          activeApproval = null;
          showNextApproval();
        }
      } else if (msg.type === "toast_notify") {
        showToast(`${msg.title || "Antigravity"}: ${msg.message || ""}`);
        if (window.PulseDeckAndroid && window.PulseDeckAndroid.notifyApproval) {
          window.PulseDeckAndroid.notifyApproval(msg.title || "Antigravity", msg.message || "", "info");
        }
      } else if (msg.type === "action_result") {
        const el = document.querySelector(`.key[data-id="${CSS.escape(msg.button_id || "")}"]`);
        if (el) {
          el.classList.add(msg.ok ? "ok" : "err");
          setTimeout(() => el.classList.remove("ok", "err"), 450);
        }
        if (msg.switch_page) {
          switchNav(msg.switch_page);
        }
        if (msg.open_webcam) {
          openWebcamMode(true);
        }
        if (msg.message) showToast(msg.message);
        else if (msg.error) showToast("Fehler: " + msg.error);
      } else if (msg.type === "webcam_settings") {
        applyCamSettings(msg.settings || {}, true);
      } else if (msg.type === "webcam_start") {
        openWebcamMode(true);
      } else if (msg.type === "webcam_stop") {
        stopWebcamStream();
      }
    };
  }

  els.tokenSaveBtn.onclick = () => {
    token = els.tokenInput.value.trim();
    localStorage.setItem("pulsedeck_token", token);
    els.tokenModal.classList.add("hidden");
    fetchInitialConfig();
    if (ws) ws.close();
  };

  function makeKeyElement(btn) {
    const tile = document.createElement("button");
    tile.type = "button";
    if (!btn) {
      tile.className = "key empty";
      return tile;
    }
    tile.className = "key";
    tile.dataset.id = btn.id;
    tile.style.setProperty("--k", btn.color || "#334155");
    tile.innerHTML = `
      <span class="k-icon">${renderIconHtml(btn)}</span>
      <span class="k-label">${escapeHtml(btn.label || "")}</span>
      ${btn.subtitle ? `<span class="k-sub">${escapeHtml(btn.subtitle)}</span>` : ""}
    `;
    tile.onclick = () => {
      vibrateMs(14);
      if (btn.action_type === "webcam") {
        openWebcamMode(true);
      }
      if (btn.action_type === "page" && btn.action_value) {
        switchNav(btn.action_value);
      }
      sendJson({ type: "trigger", button_id: btn.id });
    };
    return tile;
  }

  function renderPageBar() {
    els.pageNavItems.innerHTML = "";
    const dashBtn = document.createElement("button");
    dashBtn.type = "button";
    dashBtn.className = "pb-btn" + (activeNav === "dashboard" ? " active" : "");
    dashBtn.textContent = "🏠 Dashboard";
    dashBtn.onclick = () => switchNav("dashboard");
    els.pageNavItems.appendChild(dashBtn);

    for (const p of pages) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "pb-btn" + (activeNav === p.id ? " active" : "");
      b.textContent = p.name || p.id;
      b.onclick = () => switchNav(p.id);
      els.pageNavItems.appendChild(b);
    }
    els.navGameBtn.classList.toggle("active", activeNav === "game");
    if (els.navScreenBtn) els.navScreenBtn.classList.toggle("active", activeNav === "screen");
    els.navCamBtn.classList.toggle("active", activeNav === "webcam");
  }

  function renderCurrentDeck() {
    // Extended 12 quick keys on Tablets, compact 6 quick keys on Phones!
    els.dashQuickGrid.innerHTML = "";
    const firstPage = pages[0];
    if (firstPage && firstPage.buttons) {
      const quickCount = isTabletMode ? 12 : 6;
      for (const btn of firstPage.buttons.slice(0, quickCount)) {
        els.dashQuickGrid.appendChild(makeKeyElement(btn));
      }
    }

    // Active full deck page
    const page = pages.find((p) => p.id === activeNav) || pages[0];
    if (!page) return;
    const rows = page.rows || 3;
    const cols = page.cols || 4;
    els.deckGrid.style.setProperty("--rows", rows);
    els.deckGrid.style.setProperty("--cols", cols);
    els.deckGrid.innerHTML = "";

    const byPos = new Map();
    for (const btn of page.buttons || []) {
      byPos.set(`${btn.row}:${btn.col}`, btn);
    }
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        els.deckGrid.appendChild(makeKeyElement(byPos.get(`${r}:${c}`)));
      }
    }
  }

  function switchNav(target) {
    if (target === "game" && !lastGame.active) {
      target = "dashboard";
    }
    if (activeNav === "screen" && target !== "screen") {
      closeScreenStream();
    }
    activeNav = target;
    els.dashboardView.classList.toggle("active", target === "dashboard");
    els.webcamView.classList.toggle("active", target === "webcam");
    els.gameView.classList.toggle("active", target === "game");
    if (els.screenView) els.screenView.classList.toggle("active", target === "screen");
    els.deckView.classList.toggle("active", target !== "dashboard" && target !== "webcam" && target !== "game" && target !== "screen");
    renderPageBar();
    renderCurrentDeck();
    if (target === "screen") {
      openScreenStream();
    }
  }

  els.navGameBtn.onclick = () => switchNav("game");
  if (els.navScreenBtn) els.navScreenBtn.onclick = () => switchNav("screen");
  if (els.navLyricsBtn) els.navLyricsBtn.onclick = () => {
    els.lyricsModal.classList.remove("hidden");
    tickLyricsHighlight();
  };
  if (els.spotLyricsBtn) els.spotLyricsBtn.onclick = () => {
    els.lyricsModal.classList.remove("hidden");
    tickLyricsHighlight();
  };
  if (els.lyricsCloseBtn) els.lyricsCloseBtn.onclick = () => els.lyricsModal.classList.add("hidden");

  // Dashboard Media & Volume Shortcuts
  function triggerNamedMedia(actionVal) {
    vibrateMs(12);
    for (const p of pages) {
      for (const b of p.buttons || []) {
        if (b.action_type === "media" && b.action_value === actionVal) {
          sendJson({ type: "trigger", button_id: b.id });
          return;
        }
      }
    }
  }
  els.mPrevBtn.onclick = () => triggerNamedMedia("prevtrack");
  els.mPlayBtn.onclick = () => triggerNamedMedia("playpause");
  els.mNextBtn.onclick = () => triggerNamedMedia("nexttrack");
  els.mMuteBtn.onclick = () => triggerNamedMedia("volumemute");

  els.volSlider.oninput = () => {
    volDragging = true;
    els.volNum.textContent = els.volSlider.value;
    const tParam = token ? `?token=${encodeURIComponent(token)}` : "";
    fetch(`/api/volume/${els.volSlider.value}${tParam}`, { method: "POST" }).catch(() => {});
  };
  els.volSlider.onchange = () => { setTimeout(() => { volDragging = false; }, 400); };

  // Spotify Live Controls + Per-App Volume
  function callSpotifyAction(cmd) {
    vibrateMs(12);
    fetch(`/api/spotify/action/${encodeURIComponent(cmd)}${apiQueryToken()}`, { method: "POST" })
      .then((r) => r.json())
      .then((d) => { if (d.spotify) updateSpotifyUi(d.spotify); })
      .catch(() => {});
  }
  els.spotPrevBtn.onclick = () => callSpotifyAction("prevtrack");
  els.spotPlayBtn.onclick = () => callSpotifyAction("playpause");
  els.spotNextBtn.onclick = () => callSpotifyAction("nexttrack");
  els.spotMuteBtn.onclick = () => {
    vibrateMs(12);
    fetch(`/api/spotify/mute${apiQueryToken()}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "toggle" }),
    })
      .then((r) => r.json())
      .then((d) => { if (d.spotify) updateSpotifyUi(d.spotify); })
      .catch(() => {});
  };
  els.spotVolSlider.oninput = () => {
    spotVolDragging = true;
    els.spotVolNum.textContent = els.spotVolSlider.value;
    fetch(`/api/spotify/volume/${els.spotVolSlider.value}${apiQueryToken()}`, { method: "POST" }).catch(() => {});
  };
  els.spotVolSlider.onchange = () => { setTimeout(() => { spotVolDragging = false; }, 450); };

  // Dynamic Game-HUD Setup Apply
  els.applyGameSetupBtn.onclick = async () => {
    vibrateMs(18);
    els.applyGameSetupBtn.disabled = true;
    try {
      const resp = await fetch(`/api/game/apply-setup${apiQueryToken()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ game_id: lastGame.id || "" }),
      });
      const data = await resp.json();
      if (data.ok) {
        showToast(`✅ Optimierung übernommen (${(data.applied || []).length} Schritte)`);
      } else {
        showToast(data.message || "Keine automatische Änderung nötig");
      }
    } catch {
      showToast("Konnte PC-Optimierung nicht anwenden");
    } finally {
      els.applyGameSetupBtn.disabled = false;
    }
  };

  // Webcam Handling (with Android hardware release delay & deviceId enumeration!)
  els.navCamBtn.onclick = () => openWebcamMode(false);

  async function openWebcamMode(autoStart) {
    switchNav("webcam");
    sendJson({ type: "webcam_open" });
    if (autoStart && !streaming) {
      await startWebcamStream();
    }
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function pickCameraDeviceId(facing) {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const vids = devices.filter((d) => d.kind === "videoinput");
      if (vids.length < 2) return null;
      const wantFront = facing === "user";
      for (const d of vids) {
        const lbl = (d.label || "").toLowerCase();
        if (wantFront && (lbl.includes("front") || lbl.includes("user") || lbl.includes("selfie") || lbl.includes("facing front"))) {
          return d.deviceId;
        }
        if (!wantFront && (lbl.includes("back") || lbl.includes("rear") || lbl.includes("environment") || lbl.includes("facing back"))) {
          return d.deviceId;
        }
      }
      // Common Android ordering: 0 = back, 1 = front
      return wantFront ? vids[1].deviceId : vids[0].deviceId;
    } catch {
      return null;
    }
  }

  async function startWebcamStream() {
    if (camSwitchLock) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      els.camStatusText.textContent = "Kamera benötigt eine HTTPS-Verbindung.";
      return;
    }

    camSwitchLock = true;
    try {
      const hadStream = !!mediaStream;
      stopMediaTracksOnly();
      if (hadStream) {
        // Give Android Camera2 HAL time to release previous lens before opening front/back
        await sleep(260);
      }

      const facing = camSettings.facing || "environment";
      const res = RES_MAP[camSettings.resolution] || RES_MAP["720p"];
      const fps = Number(camSettings.fps) || 30;
      const deviceId = await pickCameraDeviceId(facing);

      const candidates = [];
      const reqFps = Math.min(30, fps);
      if (deviceId) {
        candidates.push({
          audio: false,
          video: { deviceId: { exact: deviceId }, width: { ideal: res.width }, height: { ideal: res.height }, frameRate: { ideal: reqFps, max: 60 } },
        });
        candidates.push({
          audio: false,
          video: { deviceId: { exact: deviceId }, width: { ideal: res.width }, height: { ideal: res.height } },
        });
        candidates.push({ audio: false, video: { deviceId: { exact: deviceId } } });
      }
      candidates.push({
        audio: false,
        video: { facingMode: { exact: facing }, width: { ideal: res.width }, height: { ideal: res.height }, frameRate: { ideal: reqFps } },
      });
      candidates.push({
        audio: false,
        video: { facingMode: { ideal: facing }, width: { ideal: res.width }, height: { ideal: res.height } },
      });
      candidates.push({ audio: false, video: { facingMode: facing } });
      candidates.push({ audio: false, video: true });

      let lastErr = null;
      for (const constraints of candidates) {
        try {
          mediaStream = await navigator.mediaDevices.getUserMedia(constraints);
          break;
        } catch (err) {
          lastErr = err;
        }
      }

      if (!mediaStream) {
        throw lastErr || new Error("Kamera konnte nicht gestartet werden");
      }

      els.camVideo.srcObject = mediaStream;
      await els.camVideo.play();
      await applyHardwareTrackConstraints();
      try {
        if ("wakeLock" in navigator && !wakeLock) {
          wakeLock = await navigator.wakeLock.request("screen");
        }
      } catch {}

      streaming = true;
      els.camOverlay.classList.add("hidden");
      els.camLiveBadge.classList.remove("hidden");
      els.navCamBtn.classList.add("streaming");
      els.toggleStreamBtn.textContent = "⏹ Stoppen";
      sendJson({ type: "webcam_open" });
      scheduleFrameLoop();
    } catch (err) {
      const errName = err && err.name ? `${err.name}: ` : "";
      els.camStatusText.textContent = `Kamera-Fehler (${errName}${err?.message || err})`;
      els.camOverlay.classList.remove("hidden");
    } finally {
      camSwitchLock = false;
    }
  }

  function stopMediaTracksOnly() {
    if (streamTimer) {
      clearTimeout(streamTimer);
      clearInterval(streamTimer);
      streamTimer = null;
    }
    if (vfcId && els.camVideo && els.camVideo.cancelVideoFrameCallback) {
      try { els.camVideo.cancelVideoFrameCallback(vfcId); } catch {}
      vfcId = null;
    }
    if (camWs) {
      try { camWs.close(); } catch {}
      camWs = null;
    }
    if (mediaStream) {
      for (const track of mediaStream.getTracks()) track.stop();
      mediaStream = null;
    }
    els.camVideo.srcObject = null;
  }

  function stopWebcamStream() {
    streaming = false;
    stopMediaTracksOnly();
    if (wakeLock) {
      wakeLock.release().catch(() => {});
      wakeLock = null;
    }
    els.camOverlay.classList.remove("hidden");
    els.camLiveBadge.classList.add("hidden");
    els.navCamBtn.classList.remove("streaming");
    els.toggleStreamBtn.textContent = "▶ Starten";
    sendJson({ type: "webcam_close" });
  }

  async function applyHardwareTrackConstraints() {
    if (!mediaStream) return;
    const track = mediaStream.getVideoTracks()[0];
    if (!track || !track.getCapabilities) return;
    const caps = track.getCapabilities();
    const advanced = [];
    if (caps.torch) advanced.push({ torch: !!camSettings.torch });
    if (caps.zoom && typeof camSettings.zoom === "number") {
      advanced.push({ zoom: Math.max(caps.zoom.min, Math.min(caps.zoom.max, camSettings.zoom)) });
    }
    if (advanced.length) {
      try { await track.applyConstraints({ advanced }); } catch {}
    }
  }

  function ensureCamWorker() {
    if (camWorker || typeof OffscreenCanvas === "undefined" || typeof Worker === "undefined") return camWorker;
    try {
      const src = `
        let c = null;
        self.onmessage = async (ev) => {
          const { bitmap, width, height, quality } = ev.data;
          try {
            if (!c) c = new OffscreenCanvas(width, height);
            if (c.width !== width || c.height !== height) { c.width = width; c.height = height; }
            const ctx = c.getContext("2d", { alpha: false });
            ctx.drawImage(bitmap, 0, 0, width, height);
            bitmap.close();
            const blob = await c.convertToBlob({ type: "image/jpeg", quality });
            const buf = await blob.arrayBuffer();
            self.postMessage({ ok: true, buf, width, height }, [buf]);
          } catch (e) {
            try { bitmap.close(); } catch {}
            self.postMessage({ ok: false });
          }
        };
      `;
      const url = URL.createObjectURL(new Blob([src], { type: "application/javascript" }));
      camWorker = new Worker(url);
    } catch {
      camWorker = null;
    }
    return camWorker;
  }

  function openFastCamSocket() {
    if (camWs && (camWs.readyState === WebSocket.OPEN || camWs.readyState === WebSocket.CONNECTING)) return;
    // Plain LAN ws:// on port 8444 skips per-frame TLS overhead inside Android APK (mixed-content allowed)
    if (window.location.protocol === "https:" && !window.PulseDeckAndroid) return;
    try {
      const tParam = token ? `?token=${encodeURIComponent(token)}` : "";
      const fastSock = new WebSocket(`ws://${window.location.hostname}:${hostHttpPort}/ws/cam_up${tParam}`);
      fastSock.binaryType = "arraybuffer";
      fastSock.onerror = () => {
        if (camWs === fastSock) camWs = null;
      };
      fastSock.onclose = () => {
        if (camWs === fastSock) camWs = null;
      };
      camWs = fastSock;
    } catch {
      camWs = null;
    }
  }

  function scheduleFrameLoop() {
    if (streamTimer) { clearTimeout(streamTimer); clearInterval(streamTimer); streamTimer = null; }
    if (vfcId && els.camVideo.cancelVideoFrameCallback) {
      try { els.camVideo.cancelVideoFrameCallback(vfcId); } catch {}
      vfcId = null;
    }
    frameEncoding = false;
    autoScale = 1.0;
    jpegQuality = 0.60;
    slowStreak = 0;
    fastStreak = 0;
    openFastCamSocket();

    const targetFps = Math.max(5, Math.min(60, Number(camSettings.fps) || 30));
    const minIntervalMs = Math.round(1000 / targetFps);
    const worker = ensureCamWorker();
    const ctx = els.captureCanvas.getContext("2d", { alpha: false, desynchronized: true });

    let lastSentAt = 0;
    let hudCount = 0;
    let hudT0 = performance.now();
    let activeW = 0;
    let activeH = 0;

    const activeWs = () => (camWs && camWs.readyState === WebSocket.OPEN ? camWs : ws);

    const recordFrameDone = (startMs, tw, th, byteLen) => {
      const dt = performance.now() - startMs;
      hudCount++;
      activeW = tw;
      activeH = th;
      const now = performance.now();
      if (now - hudT0 >= 800) {
        const curFps = ((hudCount * 1000) / (now - hudT0)).toFixed(1);
        els.camLiveBadge.textContent = `● LIVE · ${curFps} FPS · ${tw}×${th} · ${Math.round(byteLen / 1024)} KB`;
        hudCount = 0;
        hudT0 = now;
      }

      // Auto-FPS Autopilot: if 1080p software JPEG encode lags (<18 FPS), scale encode target smoothly
      if (dt > 55) {
        slowStreak++;
        fastStreak = 0;
        if (slowStreak >= 3) {
          slowStreak = 0;
          if (autoScale > 0.7) { autoScale = 0.67; jpegQuality = 0.56; }
          else if (autoScale > 0.55) { autoScale = 0.50; jpegQuality = 0.52; }
          else if (autoScale > 0.42) { autoScale = 0.38; jpegQuality = 0.46; }
        }
      } else if (dt < 22) {
        fastStreak++;
        slowStreak = 0;
        if (fastStreak >= 40 && autoScale < 1.0) {
          fastStreak = 0;
          autoScale = autoScale < 0.5 ? 0.50 : autoScale < 0.67 ? 0.67 : 1.0;
        }
      } else {
        slowStreak = 0;
      }
    };

    if (worker) {
      worker.onmessage = (ev) => {
        const tStart = worker._lastStart || performance.now();
        frameEncoding = false;
        const res = ev.data;
        const sock = activeWs();
        if (res && res.ok && streaming && sock && sock.readyState === WebSocket.OPEN && sock.bufferedAmount < 512 * 1024) {
          sock.send(res.buf);
          recordFrameDone(tStart, res.width, res.height, res.buf.byteLength);
        }
      };
    }

    const processOneFrame = () => {
      if (!streaming) return;
      const now = performance.now();
      const sock = activeWs();
      if (
        !camSettings.paused &&
        !frameEncoding &&
        sock &&
        sock.readyState === WebSocket.OPEN &&
        sock.bufferedAmount < 512 * 1024 &&
        (targetFps >= 30 || now - lastSentAt >= minIntervalMs * 0.72)
      ) {
        const vw = els.camVideo.videoWidth;
        const vh = els.camVideo.videoHeight;
        if (vw > 0 && vh > 0) {
          const cap = RES_MAP[camSettings.resolution] || RES_MAP["720p"];
          const baseScale = Math.min(1.0, cap.width / vw);
          const scale = baseScale * autoScale;
          const tw = Math.max(160, (Math.round(vw * scale) & ~1));
          const th = Math.max(120, (Math.round(vh * scale) & ~1));

          lastSentAt = now;
          frameEncoding = true;

          if (worker && typeof createImageBitmap === "function") {
            worker._lastStart = now;
            createImageBitmap(els.camVideo, { resizeWidth: tw, resizeHeight: th, resizeQuality: "low" })
              .then((bmp) => {
                if (!streaming) { bmp.close(); frameEncoding = false; return; }
                worker.postMessage({ bitmap: bmp, width: tw, height: th, quality: jpegQuality }, [bmp]);
              })
              .catch(() => { frameEncoding = false; });
          } else {
            if (els.captureCanvas.width !== tw || els.captureCanvas.height !== th) {
              els.captureCanvas.width = tw;
              els.captureCanvas.height = th;
            }
            ctx.drawImage(els.camVideo, 0, 0, tw, th);
            els.captureCanvas.toBlob(
              async (blob) => {
                frameEncoding = false;
                const s2 = activeWs();
                if (blob && streaming && s2 && s2.readyState === WebSocket.OPEN && s2.bufferedAmount < 512 * 1024) {
                  const ab = await blob.arrayBuffer();
                  s2.send(ab);
                  recordFrameDone(now, tw, th, ab.byteLength);
                }
              },
              "image/jpeg",
              jpegQuality
            );
          }
        }
      }

      if (typeof els.camVideo.requestVideoFrameCallback === "function") {
        vfcId = els.camVideo.requestVideoFrameCallback(processOneFrame);
      } else {
        streamTimer = setTimeout(processOneFrame, Math.max(4, minIntervalMs - (performance.now() - now)));
      }
    };

    if (typeof els.camVideo.requestVideoFrameCallback === "function") {
      vfcId = els.camVideo.requestVideoFrameCallback(processOneFrame);
    } else {
      processOneFrame();
    }
  }

  function applyCamSettings(next, restartIfNeeded) {
    const prevFacing = camSettings.facing;
    const prevRes = camSettings.resolution;
    const prevFps = camSettings.fps;
    camSettings = { ...camSettings, ...next };

    els.resSelect.value = camSettings.resolution || "720p";
    els.fpsSelect.value = String(camSettings.fps || 30);
    els.zoomRange.value = String(camSettings.zoom || 1.0);
    els.zoomVal.textContent = `${Number(camSettings.zoom || 1.0).toFixed(1)}×`;
    els.torchBtn.classList.toggle("active", !!camSettings.torch);
    els.pauseBtn.classList.toggle("active", !!camSettings.paused);
    els.mirrorBtn.classList.toggle("active", !!camSettings.mirror);
    els.camVideo.style.transform = camSettings.mirror ? "scaleX(-1)" : "none";

    if (restartIfNeeded && streaming) {
      if (prevFacing !== camSettings.facing || prevRes !== camSettings.resolution) {
        startWebcamStream();
        return;
      }
      if (prevFps !== camSettings.fps) {
        scheduleFrameLoop();
      }
      applyHardwareTrackConstraints();
    }
  }

  function pushCamPatch(patch) {
    applyCamSettings(patch, true);
    sendJson({ type: "webcam_settings", settings: patch });
  }

  els.startCamBigBtn.onclick = startWebcamStream;
  els.toggleStreamBtn.onclick = () => (streaming ? stopWebcamStream() : startWebcamStream());
  els.flipCamBtn.onclick = () => pushCamPatch({ facing: camSettings.facing === "environment" ? "user" : "environment" });
  els.torchBtn.onclick = () => pushCamPatch({ torch: !camSettings.torch });
  els.pauseBtn.onclick = () => pushCamPatch({ paused: !camSettings.paused });
  els.mirrorBtn.onclick = () => pushCamPatch({ mirror: !camSettings.mirror });
  els.resSelect.onchange = () => pushCamPatch({ resolution: els.resSelect.value });
  els.fpsSelect.onchange = () => pushCamPatch({ fps: Number(els.fpsSelect.value) });
  els.zoomRange.oninput = () => pushCamPatch({ zoom: Number(els.zoomRange.value) });

  // ---------- Cactus Needle 3 Mobile AI Studio ----------
  function apiQueryToken() {
    return token ? `?token=${encodeURIComponent(token)}` : "";
  }

  function renderAiIconPreview(btn) {
    const iconPath = (btn.icon_path || btn.action_value || "").trim();
    const emoji = btn.icon || "⚡";
    aiDraftIcon = emoji;
    if (btn.action_type === "app" && (btn.has_exe_icon || iconPath)) {
      const tq = token ? `&token=${encodeURIComponent(token)}` : "";
      const url = `/api/icons/preview?path=${encodeURIComponent(iconPath)}&label=${encodeURIComponent(btn.label || "")}${tq}`;
      els.aiIconBox.innerHTML = `<img src="${url}" alt="" onerror="this.replaceWith(document.createTextNode('${escapeHtml(emoji)}'))">`;
      return;
    }
    els.aiIconBox.textContent = emoji;
  }

  function populateAiForm(btn) {
    els.aiEditLabel.value = btn.label || "";
    els.aiEditSub.value = btn.subtitle || "";
    els.aiEditType.value = btn.action_type || "app";
    els.aiEditColor.value = /^#[0-9a-fA-F]{6}$/.test(btn.color || "") ? btn.color : "#2563eb";
    els.aiEditValue.value = btn.action_value || "";
    els.aiEditIconPath.value = btn.icon_path || "";
    renderAiIconPreview(btn);

    els.aiEditPage.innerHTML = "";
    for (const p of pages) {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.name || p.id;
      if (p.id === activeNav) opt.selected = true;
      els.aiEditPage.appendChild(opt);
    }
  }

  async function runMobileAiSuggest(promptText) {
    const prompt = (promptText || els.aiPromptInput.value).trim();
    if (!prompt) return;
    els.aiSearchBtn.disabled = true;
    els.aiSearchBtn.textContent = "⏳…";
    try {
      const resp = await fetch(`/api/ai/suggest${apiQueryToken()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt }),
      });
      const data = await resp.json();
      if (!data.ok) {
        showToast(data.error || "KI-Fehler");
        return;
      }
      aiCandidates = data.candidates || [];
      els.aiCandSelect.innerHTML = "";
      if (aiCandidates.length > 0) {
        aiCandidates.forEach((cand, idx) => {
          const opt = document.createElement("option");
          opt.value = String(idx);
          opt.textContent = `${cand.icon || "⚡"} ${cand.label} (${cand.source || cand.subtitle || "App"})`;
          els.aiCandSelect.appendChild(opt);
        });
        els.aiCandSelect.classList.remove("hidden");
      } else {
        els.aiCandSelect.classList.add("hidden");
      }
      els.aiMetaBadge.textContent = data.meta?.discovered_app
        ? `Gefunden (${data.meta.discovered_app}) — vor Speichern bearbeitbar`
        : "Cactus Needle 3 Vorschlag — vor Speichern bearbeitbar";
      if (data.guide && Array.isArray(data.guide.steps) && data.guide.steps.length) {
        els.aiGuideTitle.textContent = data.guide.title || "Hinweis zur Einrichtung";
        els.aiGuideSteps.innerHTML = "";
        for (const s of data.guide.steps) {
          const li = document.createElement("li");
          li.textContent = s;
          els.aiGuideSteps.appendChild(li);
        }
        els.aiGuideBox.classList.remove("hidden");
      } else {
        els.aiGuideBox.classList.add("hidden");
      }
      populateAiForm(data.button);
      els.aiPreviewBox.classList.remove("hidden");
    } catch {
      showToast("Verbindungsfehler zum PC");
    } finally {
      els.aiSearchBtn.disabled = false;
      els.aiSearchBtn.textContent = "✨ Finden";
    }
  }

  els.navAiBtn.onclick = () => {
    els.aiModal.classList.remove("hidden");
    els.aiPromptInput.focus();
  };
  els.aiCloseBtn.onclick = () => els.aiModal.classList.add("hidden");
  els.aiSearchBtn.onclick = () => runMobileAiSuggest();
  els.aiPromptInput.onkeydown = (e) => { if (e.key === "Enter") runMobileAiSuggest(); };
  document.querySelectorAll(".chip-btn").forEach((chip) => {
    chip.onclick = () => {
      els.aiPromptInput.value = chip.dataset.prompt || "";
      runMobileAiSuggest(els.aiPromptInput.value);
    };
  });
  els.aiCandSelect.onchange = () => {
    const idx = Number(els.aiCandSelect.value);
    if (aiCandidates[idx]) populateAiForm(aiCandidates[idx]);
  };
  els.aiEditIconPath.onchange = () => {
    renderAiIconPreview({
      action_type: els.aiEditType.value,
      action_value: els.aiEditValue.value,
      icon_path: els.aiEditIconPath.value,
      label: els.aiEditLabel.value,
      icon: aiDraftIcon,
    });
  };

  els.aiSaveBtn.onclick = async () => {
    const payload = {
      page_id: els.aiEditPage.value || (pages[0] && pages[0].id) || "stream",
      button: {
        label: els.aiEditLabel.value.trim() || "Button",
        subtitle: els.aiEditSub.value.trim(),
        icon: aiDraftIcon,
        icon_path: els.aiEditIconPath.value.trim(),
        color: els.aiEditColor.value || "#2563eb",
        action_type: els.aiEditType.value,
        action_value: els.aiEditValue.value.trim(),
      },
    };
    try {
      const resp = await fetch(`/api/buttons/save${apiQueryToken()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (data.ok) {
        els.aiModal.classList.add("hidden");
        els.aiPreviewBox.classList.add("hidden");
        els.aiPromptInput.value = "";
        if (data.created_page) {
          showToast(`Deck voll → „${data.created_page.name}“ automatisch erstellt!`);
        } else {
          showToast(`Button „${payload.button.label}“ gespeichert!`);
        }
        await fetchInitialConfig();
        if (data.page_id) switchNav(data.page_id);
      } else {
        showToast(data.error || "Speichern fehlgeschlagen");
      }
    } catch {
      showToast("Fehler beim Speichern");
    }
  };

  // ---------- Antigravity Mobile Confirmation System ----------
  function renderApprovalBadge() {
    const n = pendingApprovals.length;
    els.aprBadge.textContent = String(n);
    els.aprBadge.classList.toggle("hidden", n === 0);
  }

  function enqueueApproval(apr) {
    if (!apr || apr.status !== "pending") return;
    if (!pendingApprovals.some((a) => a.id === apr.id)) {
      pendingApprovals.push(apr);
    }
    renderApprovalBadge();
    if (navigator.vibrate) navigator.vibrate([120, 60, 120]);
    if (window.PulseDeckAndroid && window.PulseDeckAndroid.notifyApproval) {
      window.PulseDeckAndroid.notifyApproval(apr.title || "Antigravity Bestätigung", apr.message || "", apr.id);
    }
    if (!activeApproval) showNextApproval();
  }

  function showNextApproval() {
    if (!pendingApprovals.length) {
      activeApproval = null;
      els.approvalModal.classList.add("hidden");
      return;
    }
    activeApproval = pendingApprovals[0];
    els.aprSource.textContent = (activeApproval.source || "ANTIGRAVITY").toUpperCase();
    els.aprTitle.textContent = activeApproval.title || "Bestätigung angefordert";
    els.aprMessage.textContent = activeApproval.message || "";
    els.aprConfirmBtn.textContent = activeApproval.confirm_label || "✅ Bestätigen";
    els.aprDenyBtn.textContent = activeApproval.deny_label || "❌ Ablehnen";
    els.aprNoteInput.value = "";
    els.approvalModal.classList.remove("hidden");
  }

  async function respondActiveApproval(decision) {
    if (!activeApproval) return;
    const targetId = activeApproval.id;
    const note = els.aprNoteInput.value.trim();
    pendingApprovals = pendingApprovals.filter((a) => a.id !== targetId);
    renderApprovalBadge();
    els.approvalModal.classList.add("hidden");
    activeApproval = null;
    sendJson({ type: "approval_respond", id: targetId, decision, note });
    try {
      await fetch(`/api/approvals/${encodeURIComponent(targetId)}/respond${apiQueryToken()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, note, responder: "phone" }),
      });
    } catch {}
    showToast(decision === "approved" ? "✅ Bestätigung gesendet" : "❌ Ablehnung gesendet");
    showNextApproval();
  }

  els.aprConfirmBtn.onclick = () => respondActiveApproval("approved");
  els.aprDenyBtn.onclick = () => respondActiveApproval("rejected");
  els.aprDismissBtn.onclick = () => {
    els.approvalModal.classList.add("hidden");
    activeApproval = null;
  };
  els.navNotifyBtn.onclick = () => {
    if (pendingApprovals.length) {
      showNextApproval();
    } else {
      showToast("Keine offenen Antigravity-Bestätigungen");
    }
  };

  // ---------- Tablet 2nd Screen Streamer & Touch-Mouse Control ----------
  function closeScreenStream() {
    if (screenReconnectTimer) {
      clearTimeout(screenReconnectTimer);
      screenReconnectTimer = null;
    }
    if (screenFullscreen) setScreenFullscreen(false);
    if (screenWs) {
      try { screenWs.close(); } catch {}
      screenWs = null;
    }
  }

  function setScreenFullscreen(on) {
    screenFullscreen = !!on;
    if (els.screenToolbar) els.screenToolbar.classList.toggle("hidden", screenFullscreen);
    const bar = document.getElementById("pageBar");
    if (bar) bar.classList.toggle("hidden", screenFullscreen);
    if (els.screenExitFullBtn) els.screenExitFullBtn.classList.toggle("hidden", !screenFullscreen);
  }

  function sendScreenJson(obj) {
    if (screenWs && screenWs.readyState === WebSocket.OPEN) {
      screenWs.send(JSON.stringify(obj));
    }
  }

  async function drawScreenFrameBlob(blob) {
    const ctx = els.screenCanvas.getContext("2d");
    if (!ctx) return;
    if (typeof createImageBitmap === "function") {
      try {
        const bmp = await createImageBitmap(blob);
        screenImageSize = { w: bmp.width, h: bmp.height };
        if (els.screenCanvas.width !== bmp.width || els.screenCanvas.height !== bmp.height) {
          els.screenCanvas.width = bmp.width;
          els.screenCanvas.height = bmp.height;
        }
        ctx.drawImage(bmp, 0, 0);
        bmp.close();
        if (els.screenWaitBanner) els.screenWaitBanner.classList.add("hidden");
        return;
      } catch {}
    }
    const objUrl = URL.createObjectURL(blob);
    try {
      await new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => {
          screenImageSize = { w: img.naturalWidth || 1280, h: img.naturalHeight || 720 };
          if (els.screenCanvas.width !== screenImageSize.w || els.screenCanvas.height !== screenImageSize.h) {
            els.screenCanvas.width = screenImageSize.w;
            els.screenCanvas.height = screenImageSize.h;
          }
          ctx.drawImage(img, 0, 0);
          if (els.screenWaitBanner) els.screenWaitBanner.classList.add("hidden");
          resolve();
        };
        img.onerror = reject;
        img.src = objUrl;
      });
    } finally {
      URL.revokeObjectURL(objUrl);
    }
  }

  function openScreenStream(forceTls = false) {
    if (screenWs && (screenWs.readyState === WebSocket.OPEN || screenWs.readyState === WebSocket.CONNECTING)) return;
    if (screenReconnectTimer) {
      clearTimeout(screenReconnectTimer);
      screenReconnectTimer = null;
    }
    const tq = token ? `?token=${encodeURIComponent(token)}` : "";
    const useFastLanWs = !forceTls && !!window.PulseDeckAndroid && !!hostHttpPort;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsUrl = useFastLanWs
      ? `ws://${window.location.hostname}:${hostHttpPort}/ws/screen${tq}`
      : `${proto}://${window.location.host}/ws/screen${tq}`;

    els.screenStatusPill.textContent = "🖥️ Verbinde…";
    if (els.screenWaitBanner) {
      els.screenWaitBanner.textContent = "🖥️ Verbinde mit Windows-Bildschirm…";
      els.screenWaitBanner.classList.remove("hidden");
    }

    let gotOpen = false;
    const sock = new WebSocket(wsUrl);
    sock.binaryType = "blob";
    screenWs = sock;

    sock.onopen = () => {
      gotOpen = true;
      els.screenStatusPill.textContent = "🖥️ Live 2. Monitor";
      sendScreenJson({
        type: "screen_settings",
        max_width: Number(els.screenResSelect.value || 1280),
        fps: Number(els.screenFpsSelect.value || 22),
      });
    };

    sock.onerror = () => {
      if (screenWs === sock) screenWs = null;
      if (!gotOpen && useFastLanWs && activeNav === "screen") {
        openScreenStream(true);
      }
    };

    sock.onclose = () => {
      if (screenWs === sock) screenWs = null;
      els.screenStatusPill.textContent = "🖥️ Getrennt";
      if (activeNav === "screen") {
        if (els.screenWaitBanner) {
          els.screenWaitBanner.textContent = "⏳ Verbindung getrennt — verbinde erneut…";
          els.screenWaitBanner.classList.remove("hidden");
        }
        screenReconnectTimer = setTimeout(() => {
          if (activeNav === "screen") openScreenStream(false);
        }, 1400);
      }
    };

    sock.onmessage = async (ev) => {
      if (typeof ev.data === "string") {
        let msg;
        try { msg = JSON.parse(ev.data); } catch { return; }
        if (msg.type === "monitors" && Array.isArray(msg.monitors)) {
          els.screenMonitorSelect.innerHTML = "";
          for (const m of msg.monitors) {
            const opt = document.createElement("option");
            opt.value = String(m.id);
            opt.textContent = m.name || m.device;
            if (Number(m.id) === Number(msg.active_id)) opt.selected = true;
            els.screenMonitorSelect.appendChild(opt);
          }
          els.screenStatusPill.textContent = msg.has_extended_display
            ? "🖥️ Monitor 2 (Erweitert)"
            : "🖥️ Spiegel-Modus (1 Monitor)";
          if (els.screenExtendHint) {
            els.screenExtendHint.classList.toggle("hidden", !!msg.has_extended_display || screenHintDismissed);
          }
        }
        return;
      }
      if (screenDrawing || !(ev.data instanceof Blob)) return;
      screenDrawing = true;
      try {
        await drawScreenFrameBlob(ev.data);
      } catch {} finally {
        screenDrawing = false;
      }
    };
  }

  function mapCanvasCoords(clientX, clientY) {
    const rect = els.screenCanvas.getBoundingClientRect();
    const cw = rect.width || 1;
    const ch = rect.height || 1;
    const iw = screenImageSize.w || 1920;
    const ih = screenImageSize.h || 1080;
    const scale = Math.min(cw / iw, ch / ih);
    const drawW = iw * scale;
    const drawH = ih * scale;
    const offX = (cw - drawW) / 2;
    const offY = (ch - drawH) / 2;
    const nx = Math.max(0, Math.min(1, (clientX - rect.left - offX) / Math.max(1, drawW)));
    const ny = Math.max(0, Math.min(1, (clientY - rect.top - offY) / Math.max(1, drawH)));
    return { nx, ny };
  }

  if (els.screenCanvas) {
    let draggingPointer = false;
    let movedDuringTouch = false;
    let downX = 0;
    let downY = 0;
    els.screenCanvas.onpointerdown = (e) => {
      if (!screenTouchEnabled) return;
      draggingPointer = true;
      movedDuringTouch = false;
      downX = e.clientX;
      downY = e.clientY;
      const { nx, ny } = mapCanvasCoords(e.clientX, e.clientY);
      sendScreenJson({ type: "pointer", action: "move", nx, ny });
    };
    els.screenCanvas.onpointermove = (e) => {
      if (!screenTouchEnabled || !draggingPointer) return;
      if (Math.hypot(e.clientX - downX, e.clientY - downY) > 6) {
        movedDuringTouch = true;
      }
      const { nx, ny } = mapCanvasCoords(e.clientX, e.clientY);
      sendScreenJson({ type: "pointer", action: "move", nx, ny });
    };
    els.screenCanvas.onpointerup = (e) => {
      if (!screenTouchEnabled || !draggingPointer) return;
      draggingPointer = false;
      const { nx, ny } = mapCanvasCoords(e.clientX, e.clientY);
      if (!movedDuringTouch) {
        sendScreenJson({ type: "pointer", action: e.button === 2 ? "right_click" : "click", nx, ny });
      }
    };
    els.screenCanvas.onpointercancel = () => { draggingPointer = false; };
    els.screenCanvas.oncontextmenu = (e) => {
      e.preventDefault();
      if (!screenTouchEnabled) return;
      const { nx, ny } = mapCanvasCoords(e.clientX, e.clientY);
      sendScreenJson({ type: "pointer", action: "right_click", nx, ny });
    };
    els.screenCanvas.onwheel = (e) => {
      if (!screenTouchEnabled) return;
      e.preventDefault();
      const { nx, ny } = mapCanvasCoords(e.clientX, e.clientY);
      sendScreenJson({ type: "scroll", dy: e.deltaY > 0 ? -120 : 120, nx, ny });
    };
  }
  if (els.screenMonitorSelect) els.screenMonitorSelect.onchange = () => sendScreenJson({ type: "select_monitor", id: Number(els.screenMonitorSelect.value || 0) });
  if (els.screenResSelect) els.screenResSelect.onchange = () => sendScreenJson({ type: "screen_settings", max_width: Number(els.screenResSelect.value) });
  if (els.screenFpsSelect) els.screenFpsSelect.onchange = () => sendScreenJson({ type: "screen_settings", fps: Number(els.screenFpsSelect.value) });
  if (els.screenTouchBtn) els.screenTouchBtn.onclick = () => {
    screenTouchEnabled = !screenTouchEnabled;
    els.screenTouchBtn.classList.toggle("active", screenTouchEnabled);
    els.screenTouchBtn.textContent = screenTouchEnabled ? "👆 Touch-Maus: AN" : "👆 Touch-Maus: AUS";
  };
  if (els.screenRightClickBtn) els.screenRightClickBtn.onclick = () => sendScreenJson({ type: "pointer", action: "right_click", nx: 0.5, ny: 0.5 });
  if (els.screenTextBtn) els.screenTextBtn.onclick = () => {
    const txt = window.prompt("Text an PC senden:");
    if (txt) sendScreenJson({ type: "key_text", text: txt });
  };
  async function setupExtendedMonitorFromTablet() {
    try {
      const resp = await fetch(`/api/screen/setup-extended${apiQueryToken()}`, { method: "POST" });
      const data = await resp.json();
      showToast(data.message || "2. Monitor Setup am PC gestartet.");
      if (data.has_extended_display) {
        sendScreenJson({ type: "select_monitor", id: Number(data.preferred_monitor_id || 1) });
      }
    } catch {
      fetch(`/api/screen/display-settings${apiQueryToken()}`, { method: "POST" }).catch(() => {});
      showToast("Windows Anzeige-Einstellungen am PC geöffnet.");
    }
  }
  if (els.screenSetupBtn) els.screenSetupBtn.onclick = setupExtendedMonitorFromTablet;
  if (els.screenExtendNowBtn) els.screenExtendNowBtn.onclick = setupExtendedMonitorFromTablet;
  if (els.screenHintDismissBtn) els.screenHintDismissBtn.onclick = () => {
    screenHintDismissed = true;
    if (els.screenExtendHint) els.screenExtendHint.classList.add("hidden");
  };
  if (els.screenRefreshBtn) els.screenRefreshBtn.onclick = () => {
    closeScreenStream();
    openScreenStream(false);
  };
  if (els.screenFullBtn) els.screenFullBtn.onclick = () => setScreenFullscreen(true);
  if (els.screenExitFullBtn) els.screenExitFullBtn.onclick = () => setScreenFullscreen(false);

  // ---------- Individual Customizer & Preferences ----------
  els.navSettingsBtn.onclick = () => {
    populatePreferencesModal();
    els.settingsModal.classList.remove("hidden");
  };
  els.settingsCloseBtn.onclick = () => els.settingsModal.classList.add("hidden");
  els.prefSaveBtn.onclick = async () => {
    const patch = {
      theme_mode: els.prefThemeSelect.value,
      accent_color: els.prefAccentInput.value,
      card_style: els.prefCardStyleSelect.value,
      device_layout: els.prefDeviceLayoutSelect ? els.prefDeviceLayoutSelect.value : "auto",
      compact_mode: els.prefCompactToggle.checked,
      show_clock: els.prefClockToggle.checked,
      show_gauges: els.prefGaugesToggle.checked,
      show_spotify_widget: els.prefSpotifyToggle.checked,
      show_lyrics: els.prefLyricsToggle ? els.prefLyricsToggle.checked : true,
      show_quick_deck: els.prefQuickDeckToggle.checked,
      spotify_auto_mute: els.prefSpotifyAutoMuteToggle.checked,
      game_hud_auto_page: els.prefGameAutoPageToggle.checked,
      keep_screen_on: els.prefKeepScreenToggle.checked,
      haptic_feedback: els.prefHapticsToggle.checked,
      notify_on_task_done: els.prefNotifyToggle.checked,
    };
    applyPreferences(patch);
    try {
      const resp = await fetch(`/api/preferences${apiQueryToken()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preferences: patch }),
      });
      const data = await resp.json();
      if (data.ok) {
        if (data.preferences) applyPreferences(data.preferences);
        els.settingsModal.classList.add("hidden");
        showToast("🎨 Design & Einstellungen synchronisiert!");
      } else {
        showToast(data.error || "Speichern fehlgeschlagen");
      }
    } catch {
      showToast("Verbindungsfehler beim Speichern");
    }
  };

  updateDeviceMode();
  fetchInitialConfig();
  connectWs();
})();
