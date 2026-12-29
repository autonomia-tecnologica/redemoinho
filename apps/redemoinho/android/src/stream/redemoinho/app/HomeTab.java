package stream.redemoinho.app;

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
 * Aba Início: o mapa isométrico da rede e, abaixo, o resumo de NAS e serviços.
 *
 * <p>O mapa vem de {@code GET /api/netmap}; o resumo continua vindo de {@code GET /api/status}. Sem
 * certificado de aparelho a aba mostra o convite ao enrollment em vez de inventar estado. O toque
 * em um nó abre o detalhe (título, tipo, estado, desde quando, endereço e metadados).
 */
final class HomeTab {

    private final Activity activity;
    private final LinearLayout root;
    private final LinearLayout mapSection;
    private final LinearLayout stateCard;
    private final TextView nasValue;
    private final LinearLayout services;
    private final TextView servicesEmpty;
    private final TextView updated;
    private final TextView error;
    private final TextView loading;
    private final LinearLayout enrollCard;
    private final TextView refresh;

    HomeTab(Activity activity, Runnable openEnroll) {
        Luna.Palette pal = Luna.PALETTE;
        this.activity = activity;
        root = Ui.column(activity);
        int pad = Ui.dp(activity, Luna.SPACE_20);
        root.setPadding(pad, pad, pad, pad);

        root.addView(Ui.display(activity, activity.getString(R.string.home_title), pal.text));
        loading = Ui.state(activity, activity.getString(R.string.home_loading), pal.muted);
        loading.setVisibility(View.GONE);
        root.addView(loading, Ui.block(activity, Luna.SPACE_12));
        error = Ui.state(activity, "", pal.bad);
        error.setVisibility(View.GONE);
        root.addView(error, Ui.block(activity, Luna.SPACE_8));

        mapSection = Ui.column(activity);
        root.addView(mapSection, Ui.block(activity, Luna.SPACE_16));

        stateCard = Ui.card(activity);
        LinearLayout nasRow = Ui.line(activity);
        nasRow.addView(Ui.label(activity, activity.getString(R.string.home_nas), pal.muted));
        TextView spacer = new TextView(activity);
        nasRow.addView(spacer, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        nasValue = Ui.state(activity, "", pal.muted);
        nasRow.addView(nasValue);
        stateCard.addView(nasRow);
        stateCard.addView(Ui.label(activity, activity.getString(R.string.home_services), pal.muted),
                Ui.block(activity, Luna.SPACE_16));
        services = Ui.column(activity);
        stateCard.addView(services, Ui.block(activity, Luna.SPACE_8));
        servicesEmpty = Ui.caption(activity,
                activity.getString(R.string.home_services_empty), pal.muted);
        servicesEmpty.setVisibility(View.GONE);
        stateCard.addView(servicesEmpty);
        root.addView(stateCard, Ui.block(activity, Luna.SPACE_16));

        updated = Ui.caption(activity, activity.getString(R.string.home_never), pal.muted);
        root.addView(updated, Ui.block(activity, Luna.SPACE_8));

        refresh = Ui.button(activity, activity.getString(R.string.home_refresh), null);
        root.addView(refresh, Ui.block(activity, Luna.SPACE_12));

        enrollCard = Ui.card(activity);
        enrollCard.addView(Ui.title(activity, activity.getString(R.string.home_enroll_title),
                pal.text));
        enrollCard.addView(Ui.body(activity, activity.getString(R.string.home_enroll_body),
                pal.muted), Ui.block(activity, Luna.SPACE_8));
        TextView enroll = Ui.buttonSecondary(activity,
                activity.getString(R.string.home_enroll), view -> openEnroll.run());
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
        error.setText(Ui.DOT + message);
        error.setVisibility(View.VISIBLE);
        nasValue.setText("");
        nasValue.setTextColor(Luna.PALETTE.muted);
        services.removeAllViews();
        servicesEmpty.setVisibility(View.GONE);
        updated.setText(activity.getString(R.string.home_never));
    }

    void show(JSONObject status) {
        Luna.Palette pal = Luna.PALETTE;
        loading.setVisibility(View.GONE);
        error.setVisibility(View.GONE);
        boolean up = "up".equals(status.optString("nas", "down"));
        nasValue.setText(Ui.DOT + activity.getString(up ? R.string.nas_up : R.string.nas_down));
        nasValue.setTextColor(up ? pal.ok : pal.bad);
        services.removeAllViews();
        JSONArray list = status.optJSONArray("services");
        int count = list == null ? 0 : list.length();
        for (int i = 0; i < count; i++) {
            JSONObject item = list.optJSONObject(i);
            if (item != null) {
                services.addView(service(item), Ui.block(activity, Luna.SPACE_8));
            }
        }
        servicesEmpty.setVisibility(count == 0 ? View.VISIBLE : View.GONE);
        updated.setText(activity.getString(R.string.home_updated,
                time(status.optString("updated_at", ""))));
        showLayers(status.optJSONObject("map"));
    }

    /** As camadas vêm prontas da API: aqui só se desenha. */
    private void showLayers(JSONObject map) {
        Luna.Palette pal = Luna.PALETTE;
        mapSection.removeAllViews();
        JSONArray layers = map == null ? null : map.optJSONArray("layers");
        stateCard.setVisibility(layers == null ? View.VISIBLE : View.GONE);
        for (int i = 0; layers != null && i < layers.length(); i++) {
            JSONObject layer = layers.optJSONObject(i);
            JSONArray rows = layer == null ? null : layer.optJSONArray("rows");
            if (rows == null) {
                continue;
            }
            LinearLayout card = Ui.card(activity);
            card.addView(Ui.label(activity, layer.optString("title"), pal.muted));
            for (int j = 0; j < rows.length(); j++) {
                JSONObject row = rows.optJSONObject(j);
                if (row != null) {
                    card.addView(layerRow(row), Ui.block(activity, Luna.SPACE_12));
                }
            }
            mapSection.addView(card, Ui.block(activity, Luna.SPACE_12));
        }
    }

    private View layerRow(JSONObject row) {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout box = Ui.column(activity);
        if (row.optBoolean("sub")) {
            box.setPadding(Ui.dp(activity, Luna.SPACE_16), 0, 0, 0);
        }
        String state = row.optString("state");
        LinearLayout line = Ui.line(activity);
        line.addView(Ui.body(activity, row.optString("name"), pal.text),
                new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        line.addView(Ui.state(activity, mark(state), color(state)));
        box.addView(line);
        if (!row.optString("detail").isEmpty()) {
            box.addView(Ui.caption(activity, row.optString("detail"), pal.muted));
        }
        LinearLayout more = Ui.column(activity);
        more.setPadding(Ui.dp(activity, Luna.SPACE_12), 0, 0, 0);
        JSONArray children = row.optJSONArray("children");
        for (int i = 0; children != null && i < children.length(); i++) {
            JSONObject child = children.optJSONObject(i);
            if (child != null) {
                more.addView(service(child), Ui.block(activity, Luna.SPACE_4));
            }
        }
        JSONArray reach = row.optJSONArray("reach");
        for (int i = 0; reach != null && i < reach.length(); i++) {
            more.addView(Ui.caption(activity,
                    activity.getString(R.string.layers_reach, reach.optString(i)), pal.muted),
                    Ui.block(activity, Luna.SPACE_4));
        }
        if (more.getChildCount() > 0) {
            more.setVisibility(View.GONE);
            box.addView(more);
            box.setOnClickListener(view -> more.setVisibility(
                    more.getVisibility() == View.GONE ? View.VISIBLE : View.GONE));
        }
        return box;
    }

    private static String mark(String state) {
        switch (state) {
            case "up":
                return "●";
            case "warn":
                return "▲";
            case "down":
                return "■";
            default:
                return "○";
        }
    }

    private static int color(String state) {
        Luna.Palette pal = Luna.PALETTE;
        switch (state) {
            case "up":
                return pal.ok;
            case "warn":
                return pal.warn;
            case "down":
                return pal.bad;
            default:
                return pal.muted;
        }
    }

    void enrolling() {
        mapSection.setVisibility(View.GONE);
        stateCard.setVisibility(View.GONE);
        refresh.setVisibility(View.GONE);
        loading.setVisibility(View.GONE);
        error.setVisibility(View.GONE);
        updated.setVisibility(View.GONE);
        enrollCard.setVisibility(View.VISIBLE);
    }

    void enrolled() {
        mapSection.setVisibility(View.VISIBLE);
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
        LinearLayout line = Ui.line(activity);
        String name = item.optString("name", "");
        TextView label = Ui.body(activity, name, pal.text);
        line.addView(label, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
        line.addView(Ui.state(activity, Ui.DOT
                        + activity.getString(up ? R.string.nas_up : R.string.nas_down),
                up ? pal.ok : pal.bad));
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
