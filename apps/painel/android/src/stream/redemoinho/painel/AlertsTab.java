package stream.redemoinho.painel;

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
 * Cada alerta traz id, título, mensagem, nível (prioridade do ntfy, 1 a 5) e o instante UTC. O
 * nível vira cor da paleta; o texto é do serviço, não do app.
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
        int pad = Ui.dp(activity, Luna.SPACE_16);
        root.setPadding(pad, pad, pad, pad);
        root.addView(Ui.text(activity, activity.getString(R.string.alerts_title),
                Luna.HEADING_SIZE, Luna.HEADING_WEIGHT, pal.text));
        note = Ui.text(activity, activity.getString(R.string.alerts_loading),
                Luna.BODY_SIZE, Luna.BODY_WEIGHT, pal.muted);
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

    void fail(String message) {
        Luna.Palette pal = Luna.PALETTE;
        list.removeAllViews();
        note.setText(message);
        note.setTextColor(pal.bad);
        note.setVisibility(View.VISIBLE);
    }

    void show(JSONObject body) {
        Luna.Palette pal = Luna.PALETTE;
        list.removeAllViews();
        JSONArray alerts = body.optJSONArray("alerts");
        if (alerts == null || alerts.length() == 0) {
            note.setText(activity.getString(R.string.alerts_empty));
            note.setTextColor(pal.muted);
            note.setVisibility(View.VISIBLE);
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
        card.addView(Ui.text(activity, alert.optString("title", ""),
                Luna.TITLE_SIZE, Luna.TITLE_WEIGHT, pal.text));
        int level = AlertLevel.rank(alert.optString("level", "default"));
        LinearLayout meta = Ui.row(activity);
        meta.addView(Ui.text(activity, activity.getString(levelName(level)),
                Luna.LABEL_SIZE, Luna.LABEL_WEIGHT, levelColor(level)));
        TextView spacer = new TextView(activity);
        meta.addView(spacer, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        meta.addView(Ui.text(activity, time(alert.optString("at", "")),
                Luna.CAPTION_SIZE, Luna.CAPTION_WEIGHT, pal.muted));
        card.addView(meta, Ui.block(activity, Luna.SPACE_8));
        String message = alert.optString("message", "");
        if (!message.isEmpty()) {
            card.addView(Ui.text(activity, message, Luna.BODY_SIZE, Luna.BODY_WEIGHT, pal.muted),
                    Ui.block(activity, Luna.SPACE_8));
        }
        return card;
    }

    private int levelColor(int level) {
        Luna.Palette pal = Luna.PALETTE;
        if (level >= 5) {
            return pal.bad;
        }
        if (level == 4) {
            return pal.warn;
        }
        if (level == 3) {
            return pal.accent;
        }
        return pal.muted;
    }

    private int levelName(int level) {
        switch (level) {
            case 1:
                return R.string.level_min;
            case 2:
                return R.string.level_low;
            case 4:
                return R.string.level_high;
            case 5:
                return R.string.level_max;
            default:
                return R.string.level_default;
        }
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
