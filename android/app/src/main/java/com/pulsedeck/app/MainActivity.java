package com.pulsedeck.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.net.http.SslError;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;
import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSession;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

public class MainActivity extends Activity {

    private static final String PREFS_NAME = "pulsedeck_prefs";
    private static final String KEY_URL = "server_url";
    private static final String APP_VERSION = "2.0.0";
    private static final int REQ_CAMERA = 1001;

    private FrameLayout rootContainer;
    private ScrollView setupView;
    private FrameLayout webContainer;
    private WebView webView;
    private EditText urlInput;
    private TextView statusLabel;
    private PermissionRequest pendingWebPermission;
    private final ExecutorService ioExecutor = Executors.newCachedThreadPool();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().setStatusBarColor(Color.parseColor("#06080b"));
        getWindow().setNavigationBarColor(Color.parseColor("#06080b"));

        rootContainer = new FrameLayout(this);
        rootContainer.setBackgroundColor(Color.parseColor("#06080b"));
        setContentView(rootContainer);

        buildSetupUi();
        buildWebUi();

        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1002);
        }

        SharedPreferences prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        String savedUrl = prefs.getString(KEY_URL, "");
        if (!savedUrl.isEmpty()) {
            urlInput.setText(savedUrl);
            connectToUrl(savedUrl);
        } else {
            showSetup();
        }
    }

    private void buildSetupUi() {
        setupView = new ScrollView(this);
        setupView.setFillViewport(true);

        LinearLayout outer = new LinearLayout(this);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setGravity(Gravity.CENTER_HORIZONTAL);
        int pad = dp(24);
        outer.setPadding(pad, dp(42), pad, pad);

        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.ic_pulsedeck_logo);
        LinearLayout.LayoutParams logoLp = new LinearLayout.LayoutParams(dp(110), dp(110));
        logoLp.bottomMargin = dp(16);
        outer.addView(logo, logoLp);

        TextView title = new TextView(this);
        title.setText("PulseDeck");
        title.setTextColor(Color.parseColor("#eef2f6"));
        title.setTextSize(28);
        title.setTypeface(null, Typeface.BOLD);
        outer.addView(title);

        TextView sub = new TextView(this);
        sub.setText("WLAN Stream Deck, Monitor & Handy-Webcam");
        sub.setTextColor(Color.parseColor("#8a94a3"));
        sub.setTextSize(14);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        subLp.bottomMargin = dp(24);
        outer.addView(sub, subLp);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(18), dp(18), dp(18));
        GradientDrawable cardBg = new GradientDrawable();
        cardBg.setColor(Color.parseColor("#0f131a"));
        cardBg.setCornerRadius(dp(18));
        cardBg.setStroke(dp(1), Color.parseColor("#2dd4bf33"));
        card.setBackground(cardBg);

        TextView lbl = new TextView(this);
        lbl.setText("PC-Server Adresse (per Suche oder QR-URL):");
        lbl.setTextColor(Color.parseColor("#cbd5e1"));
        lbl.setTextSize(13);
        card.addView(lbl);

        urlInput = new EditText(this);
        urlInput.setHint("https://192.168.178.77:8443/");
        urlInput.setHintTextColor(Color.parseColor("#5b6472"));
        urlInput.setTextColor(Color.parseColor("#eef2f6"));
        urlInput.setSingleLine(true);
        urlInput.setPadding(dp(12), dp(12), dp(12), dp(12));
        GradientDrawable inputBg = new GradientDrawable();
        inputBg.setColor(Color.parseColor("#06080b"));
        inputBg.setCornerRadius(dp(12));
        inputBg.setStroke(dp(1), Color.parseColor("#1e293b"));
        urlInput.setBackground(inputBg);
        LinearLayout.LayoutParams inLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        inLp.topMargin = dp(8);
        inLp.bottomMargin = dp(12);
        card.addView(urlInput, inLp);

        Button connectBtn = makeButton("Verbinden & Öffnen", "#0f766e", "#2dd4bf");
        connectBtn.setOnClickListener(v -> {
            String raw = urlInput.getText().toString().trim();
            if (raw.isEmpty()) {
                Toast.makeText(this, "Bitte PC-Adresse eingeben oder WLAN suchen", Toast.LENGTH_SHORT).show();
                return;
            }
            if (!raw.startsWith("http://") && !raw.startsWith("https://")) {
                raw = "https://" + raw;
            }
            connectToUrl(raw);
        });
        card.addView(connectBtn);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        rowLp.topMargin = dp(10);

        Button pasteBtn = makeButton("📋 Einfügen", "#171c26", "#334155");
        pasteBtn.setOnClickListener(v -> pasteFromClipboard());
        LinearLayout.LayoutParams b1 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        b1.rightMargin = dp(6);
        row.addView(pasteBtn, b1);

        Button scanBtn = makeButton("🔍 PC im WLAN suchen", "#be123c", "#fb7185");
        scanBtn.setOnClickListener(v -> discoverPcInLan());
        LinearLayout.LayoutParams b2 = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        b2.leftMargin = dp(6);
        row.addView(scanBtn, b2);
        card.addView(row, rowLp);

        statusLabel = new TextView(this);
        statusLabel.setTextColor(Color.parseColor("#8a94a3"));
        statusLabel.setTextSize(12);
        statusLabel.setPadding(0, dp(12), 0, 0);
        card.addView(statusLabel);

        outer.addView(card, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        setupView.addView(outer);
        rootContainer.addView(setupView);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void buildWebUi() {
        webContainer = new FrameLayout(this);
        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        webView.addJavascriptInterface(new AndroidBridge(), "PulseDeckAndroid");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                String url = error.getUrl();
                if (isPrivateLanUrl(url)) {
                    handler.proceed();
                } else {
                    handler.cancel();
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> {
                    if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                        grantVideoResources(request);
                    } else {
                        pendingWebPermission = request;
                        requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
                    }
                });
            }

            @Override
            public void onPermissionRequestCanceled(PermissionRequest request) {
                if (pendingWebPermission == request) {
                    pendingWebPermission = null;
                }
            }
        });

        webContainer.addView(webView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        Button gearBtn = new Button(this);
        gearBtn.setText("⚙");
        gearBtn.setTextColor(Color.WHITE);
        gearBtn.setTextSize(15);
        GradientDrawable gbg = new GradientDrawable();
        gbg.setColor(Color.parseColor("#AA0e1116"));
        gbg.setCornerRadius(dp(18));
        gbg.setStroke(dp(1), Color.parseColor("#334155"));
        gearBtn.setBackground(gbg);
        gearBtn.setOnClickListener(v -> showSetup());

        FrameLayout.LayoutParams gearLp = new FrameLayout.LayoutParams(dp(38), dp(38));
        gearLp.gravity = Gravity.TOP | Gravity.END;
        gearLp.rightMargin = dp(10);
        gearLp.topMargin = dp(10);
        webContainer.addView(gearBtn, gearLp);

        webContainer.setVisibility(View.GONE);
        rootContainer.addView(webContainer);
    }

    private void grantVideoResources(PermissionRequest request) {
        List<String> allowed = new ArrayList<>();
        for (String res : request.getResources()) {
            if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(res)
                    || PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)) {
                allowed.add(res);
            }
        }
        if (allowed.isEmpty()) {
            request.grant(request.getResources());
        } else {
            request.grant(allowed.toArray(new String[0]));
        }
    }

    private Button makeButton(String text, String fillHex, String strokeHex) {
        Button btn = new Button(this);
        btn.setText(text);
        btn.setAllCaps(false);
        btn.setTextColor(Color.WHITE);
        btn.setTextSize(14);
        btn.setTypeface(null, Typeface.BOLD);
        btn.setPadding(dp(14), dp(12), dp(14), dp(12));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor(fillHex));
        bg.setCornerRadius(dp(11));
        bg.setStroke(dp(1), Color.parseColor(strokeHex));
        btn.setBackground(bg);
        return btn;
    }

    private void showSetup() {
        webContainer.setVisibility(View.GONE);
        setupView.setVisibility(View.VISIBLE);
    }

    private void connectToUrl(String url) {
        getSharedPreferences(PREFS_NAME, MODE_PRIVATE).edit().putString(KEY_URL, url).apply();
        setupView.setVisibility(View.GONE);
        webContainer.setVisibility(View.VISIBLE);
        webView.loadUrl(url);
        checkMandatoryUpdate(url);
    }

    private void checkMandatoryUpdate(final String fullUrl) {
        ioExecutor.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    Uri u = Uri.parse(fullUrl);
                    final String origin = u.getScheme() + "://" + u.getAuthority();
                    URL api = new URL(origin + "/api/update/status?client=android&version=" + APP_VERSION);
                    HttpURLConnection conn = (HttpURLConnection) api.openConnection();
                    if (conn instanceof HttpsURLConnection) {
                        SSLContext sc = SSLContext.getInstance("TLS");
                        sc.init(null, new TrustManager[]{new X509TrustManager() {
                            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
                            public void checkClientTrusted(X509Certificate[] c, String a) {}
                            public void checkServerTrusted(X509Certificate[] c, String a) {}
                        }}, new java.security.SecureRandom());
                        ((HttpsURLConnection) conn).setSSLSocketFactory(sc.getSocketFactory());
                        ((HttpsURLConnection) conn).setHostnameVerifier(new HostnameVerifier() {
                            public boolean verify(String h, SSLSession s) { return true; }
                        });
                    }
                    conn.setConnectTimeout(3500);
                    conn.setReadTimeout(3500);
                    if (conn.getResponseCode() != 200) return;
                    BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream()));
                    StringBuilder sb = new StringBuilder();
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                    br.close();
                    JSONObject obj = new JSONObject(sb.toString());
                    if (!obj.optBoolean("update_available", false)) return;
                    final String latest = obj.optString("latest_version", "Neu");
                    String apkUrl = obj.optString("apk_url", "");
                    if (apkUrl.isEmpty()) apkUrl = origin + "/download/PulseDeck.apk";
                    final String dlTarget = apkUrl;
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            final AlertDialog dlg = new AlertDialog.Builder(MainActivity.this)
                                    .setTitle("Pflicht-Update verfügbar (v" + latest + ")")
                                    .setMessage("Eine neue PulseDeck-Version ist auf GitHub verfügbar (v" + APP_VERSION + " → v" + latest + ").\n\nBitte installiere das Update, um fortzufahren.")
                                    .setCancelable(false)
                                    .setPositiveButton("⬇ Update installieren", null)
                                    .setNeutralButton("🔄 Neu prüfen", null)
                                    .create();
                            dlg.show();
                            dlg.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(new View.OnClickListener() {
                                @Override
                                public void onClick(View v) {
                                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(dlTarget)));
                                }
                            });
                            dlg.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(new View.OnClickListener() {
                                @Override
                                public void onClick(View v) {
                                    dlg.dismiss();
                                    checkMandatoryUpdate(fullUrl);
                                }
                            });
                        }
                    });
                } catch (Exception ignored) {
                }
            }
        });
    }

    private void pasteFromClipboard() {
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cm != null && cm.hasPrimaryClip()) {
            ClipData data = cm.getPrimaryClip();
            if (data != null && data.getItemCount() > 0) {
                CharSequence txt = data.getItemAt(0).coerceToText(this);
                urlInput.setText(txt.toString().trim());
            }
        }
    }

    private void discoverPcInLan() {
        WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        if (wm == null) {
            statusLabel.setText("WLAN nicht verfügbar.");
            return;
        }
        WifiInfo info = wm.getConnectionInfo();
        int ipInt = info != null ? info.getIpAddress() : 0;
        if (ipInt == 0) {
            statusLabel.setText("Bitte Handy zuerst mit dem WLAN verbinden.");
            return;
        }
        String prefix = String.format(Locale.US, "%d.%d.%d.",
                (ipInt & 0xff), (ipInt >> 8 & 0xff), (ipInt >> 16 & 0xff));
        statusLabel.setText("Suche PulseDeck im WLAN (" + prefix + "1–254)…");

        ExecutorService pool = Executors.newFixedThreadPool(32);
        AtomicBoolean found = new AtomicBoolean(false);
        for (int i = 1; i <= 254; i++) {
            final String host = prefix + i;
            pool.submit(() -> {
                if (found.get()) return;
                try {
                    URL u = new URL("http://" + host + ":8444/api/status");
                    HttpURLConnection conn = (HttpURLConnection) u.openConnection();
                    conn.setConnectTimeout(450);
                    conn.setReadTimeout(450);
                    if (conn.getResponseCode() == 200) {
                        if (found.compareAndSet(false, true)) {
                            String foundUrl = "https://" + host + ":8443/";
                            runOnUiThread(() -> {
                                urlInput.setText(foundUrl);
                                statusLabel.setText("PC gefunden: " + host + " — verbinde…");
                                connectToUrl(foundUrl);
                            });
                        }
                    }
                    conn.disconnect();
                } catch (Exception ignored) {
                }
            });
        }
        pool.shutdown();
    }

    private static boolean isPrivateLanUrl(String urlStr) {
        try {
            Uri uri = Uri.parse(urlStr);
            String host = uri.getHost();
            if (host == null) return false;
            if (host.equals("localhost") || host.equals("127.0.0.1")) return true;
            InetAddress addr = InetAddress.getByName(host);
            return addr.isSiteLocalAddress() || addr.isLoopbackAddress();
        } catch (Exception e) {
            return false;
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode == REQ_CAMERA && pendingWebPermission != null) {
            if (grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                grantVideoResources(pendingWebPermission);
            } else {
                pendingWebPermission.deny();
            }
            pendingWebPermission = null;
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
    }

    @Override
    public void onBackPressed() {
        if (webContainer.getVisibility() == View.VISIBLE && webView.canGoBack()) {
            webView.goBack();
        } else if (webContainer.getVisibility() == View.VISIBLE) {
            showSetup();
        } else {
            super.onBackPressed();
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private class AndroidBridge {
        private static final String CHANNEL_ID = "pulsedeck_alerts";

        @JavascriptInterface
        public void vibrate(int ms) {
            try {
                Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v == null) return;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    v.vibrate(VibrationEffect.createOneShot(Math.max(20, ms), VibrationEffect.DEFAULT_AMPLITUDE));
                } else {
                    v.vibrate(Math.max(20, ms));
                }
            } catch (Exception ignored) {
            }
        }

        @JavascriptInterface
        public void notifyApproval(String title, String body, String id) {
            vibrate(140);
            try {
                NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
                if (nm == null) return;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    NotificationChannel ch = new NotificationChannel(
                            CHANNEL_ID, "PulseDeck & Antigravity", NotificationManager.IMPORTANCE_HIGH);
                    nm.createNotificationChannel(ch);
                }
                Intent intent = new Intent(MainActivity.this, MainActivity.class);
                intent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                int flags = Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_IMMUTABLE : 0;
                PendingIntent pi = PendingIntent.getActivity(MainActivity.this, 0, intent, flags);

                Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                        ? new Notification.Builder(MainActivity.this, CHANNEL_ID)
                        : new Notification.Builder(MainActivity.this);
                builder.setSmallIcon(R.drawable.ic_pulsedeck_logo)
                        .setContentTitle(title != null ? title : "Antigravity")
                        .setContentText(body != null ? body : "")
                        .setStyle(new Notification.BigTextStyle().bigText(body != null ? body : ""))
                        .setAutoCancel(true)
                        .setContentIntent(pi);
                nm.notify((id != null ? id.hashCode() : 101) & 0x7fffffff, builder.build());
            } catch (Exception ignored) {
            }
        }

        @JavascriptInterface
        public void setKeepScreenOn(final boolean keepOn) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        if (keepOn) {
                            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        } else {
                            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        }
                    } catch (Exception ignored) {
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean isTabletDevice() {
            try {
                return getResources().getConfiguration().smallestScreenWidthDp >= 600;
            } catch (Exception ignored) {
                return false;
            }
        }

        @JavascriptInterface
        public void setStatusColor(final String hexColor) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        int c = Color.parseColor(hexColor != null && hexColor.startsWith("#") ? hexColor : "#06080b");
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                            getWindow().setStatusBarColor(c);
                            getWindow().setNavigationBarColor(c);
                        }
                    } catch (Exception ignored) {
                    }
                }
            });
        }
    }
}
