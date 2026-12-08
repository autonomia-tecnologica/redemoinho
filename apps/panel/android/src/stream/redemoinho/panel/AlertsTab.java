package stream.redemoinho.panel;

import android.app.Activity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import org.json.JSONArray;
import org.json.JSONObject;
import stream.redemoinho.luna.Luna;

/**
 * Aba Alertas: o histórico persistido pela API ({@code GET /api/alerts}).
 *
 * Cada alerta segue o esquema do padrão operacional: título, mensagem, ativo, estado e desde quando.
 * A cor é derivada de {@code severity} e {@code state} por {@link AlertLevel}; a palavra do estado
 * acompanha a cor. A leitura é somente leitura: a aba não reconhece nem resolve alerta.
 */
final class AlertsTab {

    private final Activity activity;
    private final LinearLayout root;
    private final LinearLayout list;
    private final TextView note;

    AlertsTab(Activity activity) {
        Luna.Palette pal = Luna.PALETTE;
        this.activity = activity;
        root = Ui.column(activity);
        int pad = Ui.dp(activity, Luna.SPACE_20);
        root.setPadding(pad, pad, pad, pad);
        root.addView(Ui.display(activity, activity.getString(R.string.alerts_title), pal.text));
        note = Ui.state(activity, activity.getString(R.string.alerts_loading), pal.muted);
        root.addView(note, Ui.block(activity, Luna.SPACE_12));
        list = Ui.column(activity);
        root.addView(list, Ui.block(activity, Luna.SPACE_8));
    }

    LinearLayout view() {
        return root;
    }

    void loading() {
        Luna.Palette pal = Luna.PALETTE;
        list.removeAllViews();
        note.setText(activity.getString(R.string.alerts_loading));
        note.setTextColor(pal.muted);
        note.setVisibility(View.VISIBLE);
    }

    void fail(String message, Runnable retry) {
        Luna.Palette pal = Luna.PALETTE;
        list.removeAllViews();
        note.setText(Ui.DOT + message);
        note.setTextColor(pal.bad);
        note.setVisibility(View.VISIBLE);
        if (retry != null) {
            list.addView(Ui.buttonSecondary(activity,
                    activity.getString(R.string.entry_retry), view -> retry.run()),
                    Ui.block(activity, Luna.SPACE_12));
        }
    }

    /** Sem certificado a aba explica por que depende dele e leva ao enrollment. */
    void needsCert(Runnable openEnroll) {
        list.removeAllViews();
        note.setVisibility(View.GONE);
        LinearLayout box = Ui.empty(activity,
                activity.getString(R.string.alerts_needs_cert_title),
                activity.getString(R.string.alerts_needs_cert_body));
        TextView action = Ui.buttonSecondary(activity,
                activity.getString(R.string.alerts_enroll), view -> openEnroll.run());
        box.addView(action, Ui.block(activity, Luna.SPACE_16));
        list.addView(box);
    }

    void show(JSONObject body) {
        list.removeAllViews();
        JSONArray alerts = body.optJSONArray("alerts");
        if (alerts == null || alerts.length() == 0) {
            note.setVisibility(View.GONE);
            list.addView(Ui.empty(activity, activity.getString(R.string.alerts_empty),
                    activity.getString(R.string.alerts_empty_body)));
            return;
        }
        note.setVisibility(View.GONE);
        for (int i = 0; i < alerts.length(); i++) {
            JSONObject alert = alerts.optJSONObject(i);
            if (alert != null) {
                list.addView(card(alert), Ui.block(activity, Luna.SPACE_8));
            }
        }
    }

    private View card(JSONObject alert) {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout card = Ui.card(activity);
        card.addView(Ui.title(activity, alert.optString("title", ""), pal.text));
        String severity = alert.optString("severity", "");
        String state = alert.optString("state", "open");
        int color = roleColor(AlertLevel.colorRole(severity, state));
        LinearLayout meta = Ui.row(activity);
        meta.addView(Ui.state(activity, Ui.DOT + stateName(state), color));
        TextView spacer = new TextView(activity);
        meta.addView(spacer, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        meta.addView(Ui.caption(activity, when(alert), pal.muted));
        card.addView(meta, Ui.block(activity, Luna.SPACE_8));
        String message = alert.optString("message", "");
        if (!message.isEmpty()) {
            card.addView(Ui.body(activity, message, pal.muted),
                    Ui.block(activity, Luna.SPACE_8));
        }
        if ("stale".equals(alert.optString("freshness", ""))) {
            card.addView(Ui.caption(activity, activity.getString(R.string.alerts_stale),
                    pal.warn), Ui.block(activity, Luna.SPACE_8));
        }
        return card;
    }

    /** Papel de Luna vira cor da paleta; nenhum valor literal no app. */
    private int roleColor(String role) {
        Luna.Palette pal = Luna.PALETTE;
        if ("bad".equals(role)) {
            return pal.bad;
        }
        if ("warn".equals(role)) {
            return pal.warn;
        }
        if ("accent".equals(role)) {
            return pal.accent;
        }
        return pal.muted;
    }

    private int stateName(String state) {
        if ("acknowledged".equals(state)) {
            return R.string.alert_state_acknowledged;
        }
        if ("resolved".equals(state)) {
            return R.string.alert_state_resolved;
        }
        return R.string.alert_state_open;
    }

    /** Ativo e desde quando, com o texto do padrão; alerta antigo cai no campo legado. */
    private String when(JSONObject alert) {
        String stamp = time(alert.optString("since", alert.optString("at", "")));
        String asset = alert.optString("asset", "");
        if (stamp.isEmpty()) {
            return asset;
        }
        String since = activity.getString(R.string.alerts_since, stamp);
        return asset.isEmpty() ? since : asset + " · " + since;
    }

    private String time(String iso) {
        if (iso.isEmpty()) {
            return "";
        }
        try {
            return DateTimeFormatter.ofPattern("dd/MM HH:mm")
                    .format(Instant.parse(iso).atZone(ZoneId.systemDefault()));
        } catch (RuntimeException e) {
            return iso;
        }
    }
}
