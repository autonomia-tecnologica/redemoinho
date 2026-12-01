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
 * Aba Início: o estado do painel lido de {@code GET /api/status}.
 *
 * O NAS tem linha própria (`nas: up|down`) e os serviços vêm da lista. Sem certificado de aparelho
 * a aba mostra o convite ao enrollment em vez de inventar estado.
 */
final class HomeTab {

    private final Activity activity;
    private final LinearLayout root;
    private final LinearLayout stateCard;
    private final TextView nasValue;
    private final LinearLayout services;
    private final TextView updated;
    private final TextView error;
    private final TextView loading;
    private final LinearLayout enrollCard;
    private final TextView refresh;

    HomeTab(Activity activity, Runnable openEnroll) {
        Luna.Palette pal = Luna.PALETTE;
        this.activity = activity;
        root = Ui.column(activity);
        int pad = Ui.dp(activity, Luna.SPACE_16);
        root.setPadding(pad, pad, pad, pad);

        root.addView(Ui.text(activity, activity.getString(R.string.home_title),
                Luna.HEADING_SIZE, Luna.HEADING_WEIGHT, pal.text));
        loading = Ui.text(activity, activity.getString(R.string.home_loading),
                Luna.BODY_SIZE, Luna.BODY_WEIGHT, pal.muted);
        loading.setVisibility(View.GONE);
        root.addView(loading, Ui.block(activity, Luna.SPACE_12));
        error = Ui.text(activity, "", Luna.CAPTION_SIZE, Luna.CAPTION_WEIGHT, pal.bad);
        error.setVisibility(View.GONE);
        root.addView(error, Ui.block(activity, Luna.SPACE_8));

        stateCard = Ui.card(activity);
        LinearLayout nasRow = Ui.row(activity);
        nasRow.addView(Ui.label(activity, activity.getString(R.string.home_nas), pal.muted));
        TextView spacer = new TextView(activity);
        nasRow.addView(spacer, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        nasValue = Ui.text(activity, "", Luna.STATE_SIZE, Luna.STATE_WEIGHT, pal.muted);
        nasRow.addView(nasValue);
        stateCard.addView(nasRow);
        stateCard.addView(Ui.label(activity, activity.getString(R.string.home_services), pal.muted),
                Ui.block(activity, Luna.SPACE_16));
        services = Ui.column(activity);
        stateCard.addView(services, Ui.block(activity, Luna.SPACE_8));
        root.addView(stateCard, Ui.block(activity, Luna.SPACE_16));

        updated = Ui.text(activity, activity.getString(R.string.home_never),
                Luna.CAPTION_SIZE, Luna.CAPTION_WEIGHT, pal.muted);
        root.addView(updated, Ui.block(activity, Luna.SPACE_8));

        refresh = Ui.button(activity, activity.getString(R.string.home_refresh), null);
        root.addView(refresh, Ui.block(activity, Luna.SPACE_12));

        enrollCard = Ui.card(activity);
        enrollCard.addView(Ui.text(activity, activity.getString(R.string.home_enroll_title),
                Luna.TITLE_SIZE, Luna.TITLE_WEIGHT, pal.text));
        enrollCard.addView(Ui.text(activity, activity.getString(R.string.home_enroll_body),
                Luna.BODY_SIZE, Luna.BODY_WEIGHT, pal.muted), Ui.block(activity, Luna.SPACE_8));
        TextView enroll = Ui.button(activity, activity.getString(R.string.home_enroll),
                view -> openEnroll.run());
        enrollCard.addView(enroll, Ui.block(activity, Luna.SPACE_16));
        enrollCard.setVisibility(View.GONE);
        root.addView(enrollCard, Ui.block(activity, Luna.SPACE_16));
    }

    LinearLayout view() {
        return root;
    }

    void onRefresh(View.OnClickListener click) {
        refresh.setOnClickListener(click);
    }

    void loading() {
        Luna.Palette pal = Luna.PALETTE;
        loading.setVisibility(View.VISIBLE);
        error.setVisibility(View.GONE);
        nasValue.setText(activity.getString(R.string.home_loading));
        nasValue.setTextColor(pal.muted);
    }

    void fail(String message) {
        loading.setVisibility(View.GONE);
        error.setText(message);
        error.setVisibility(View.VISIBLE);
        nasValue.setText("");
        nasValue.setTextColor(Luna.PALETTE.muted);
        services.removeAllViews();
        updated.setText(activity.getString(R.string.home_never));
    }

    void show(JSONObject status) {
        Luna.Palette pal = Luna.PALETTE;
        loading.setVisibility(View.GONE);
        error.setVisibility(View.GONE);
        boolean up = "up".equals(status.optString("nas", "down"));
        nasValue.setText(activity.getString(up ? R.string.nas_up : R.string.nas_down));
        nasValue.setTextColor(up ? pal.ok : pal.bad);
        services.removeAllViews();
        JSONArray list = status.optJSONArray("services");
        if (list != null) {
            for (int i = 0; i < list.length(); i++) {
                JSONObject item = list.optJSONObject(i);
                if (item != null) {
                    services.addView(service(item), Ui.block(activity, Luna.SPACE_8));
                }
            }
        }
        updated.setText(activity.getString(R.string.home_updated,
                time(status.optString("updated_at", ""))));
    }

    void enrolling() {
        stateCard.setVisibility(View.GONE);
        refresh.setVisibility(View.GONE);
        loading.setVisibility(View.GONE);
        error.setVisibility(View.GONE);
        updated.setVisibility(View.GONE);
        enrollCard.setVisibility(View.VISIBLE);
    }

    void enrolled() {
        stateCard.setVisibility(View.VISIBLE);
        refresh.setVisibility(View.VISIBLE);
        updated.setVisibility(View.VISIBLE);
        enrollCard.setVisibility(View.GONE);
    }

    /** Certificado perto do fim: o estado continua na tela e o convite ao renewal aparece. */
    void offerEnrollment() {
        enrollCard.setVisibility(View.VISIBLE);
    }

    private View service(JSONObject item) {
        Luna.Palette pal = Luna.PALETTE;
        boolean up = "up".equals(item.optString("state", "down"));
        LinearLayout line = Ui.row(activity);
        String name = item.optString("name", "");
        TextView label = Ui.text(activity, name, Luna.BODY_SIZE, Luna.BODY_WEIGHT, pal.text);
        line.addView(label, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        line.addView(Ui.text(activity, "● "
                        + activity.getString(up ? R.string.nas_up : R.string.nas_down),
                Luna.STATE_SIZE, Luna.STATE_WEIGHT, up ? pal.ok : pal.bad));
        return line;
    }

    private String time(String iso) {
        if (iso.isEmpty()) {
            return activity.getString(R.string.home_never);
        }
        try {
            return DateTimeFormatter.ofPattern("dd/MM HH:mm")
                    .format(Instant.parse(iso).atZone(ZoneId.systemDefault()));
        } catch (RuntimeException e) {
            return iso;
        }
    }
}
