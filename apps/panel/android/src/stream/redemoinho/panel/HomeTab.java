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
    private final NetmapView mapView;
    private final TextView mapCaption;
    private final LinearLayout detailCard;
    private final LinearLayout detailBody;
    private final TextView detailTitle;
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
        mapSection.addView(Ui.label(activity, activity.getString(R.string.netmap_title), pal.muted),
                Ui.block(activity, Luna.SPACE_8));
        mapView = new NetmapView(activity);
        mapView.setListener(this::showDetail);
        int mapHeight = Math.max(Ui.dp(activity, 240),
                Math.round(activity.getResources().getDisplayMetrics().heightPixels * 0.55f));
        mapSection.addView(mapView, new LinearLayout.LayoutParams(Ui.MATCH, mapHeight));
        mapCaption = Ui.caption(activity, activity.getString(R.string.netmap_loading), pal.muted);
        mapSection.addView(mapCaption, Ui.block(activity, Luna.SPACE_8));

        detailCard = Ui.card(activity);
        detailTitle = Ui.title(activity, "", pal.text);
        detailCard.addView(detailTitle);
        detailBody = Ui.column(activity);
        detailCard.addView(detailBody, Ui.block(activity, Luna.SPACE_8));
        detailCard.setVisibility(View.GONE);
        mapSection.addView(detailCard, Ui.block(activity, Luna.SPACE_12));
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
    }

    void mapLoading() {
        mapCaption.setText(activity.getString(R.string.netmap_loading));
    }

    void mapFail(String message) {
        mapView.setGraph(NetmapGraph.empty());
        detailCard.setVisibility(View.GONE);
        mapCaption.setText(Ui.DOT + message);
    }

    void showMap(JSONObject document) {
        NetmapGraph graph = NetmapGraph.parse(document);
        mapView.setGraph(graph);
        detailCard.setVisibility(View.GONE);
        if (graph.nodes.isEmpty()) {
            mapCaption.setText(activity.getString(R.string.netmap_empty));
            return;
        }
        mapCaption.setText(activity.getString(R.string.netmap_updated,
                time(graph.generatedAt == null ? "" : graph.generatedAt),
                activity.getString(R.string.netmap_tap)));
    }

    private void showDetail(NetmapNode node) {
        Luna.Palette pal = Luna.PALETTE;
        detailTitle.setText(node.label);
        detailBody.removeAllViews();
        String type = node.role.isEmpty() ? node.shape : node.role;
        detailBody.addView(Ui.caption(activity,
                activity.getString(R.string.netmap_detail_meta, type, stateWord(node.state)),
                NetmapView.colorFor(node.state)), Ui.block(activity, Luna.SPACE_4));
        detailBody.addView(Ui.body(activity, node.reason == null ? "" : node.reason, pal.text),
                Ui.block(activity, Luna.SPACE_4));
        detailBody.addView(Ui.caption(activity, since(node.since), pal.muted),
                Ui.block(activity, Luna.SPACE_4));
        detailBody.addView(Ui.caption(activity,
                activity.getString(R.string.netmap_address,
                        node.address == null ? activity.getString(R.string.netmap_unknown)
                                : node.address),
                pal.muted), Ui.block(activity, Luna.SPACE_4));
        detailBody.addView(Ui.caption(activity,
                activity.getString(R.string.netmap_source, node.source), pal.muted),
                Ui.block(activity, Luna.SPACE_4));
        if (node.summary != null) {
            detailBody.addView(Ui.body(activity, node.summary, pal.text),
                    Ui.block(activity, Luna.SPACE_8));
        }
        if (node.docs != null) {
            detailBody.addView(Ui.caption(activity,
                    activity.getString(R.string.netmap_docs, node.docs), pal.muted),
                    Ui.block(activity, Luna.SPACE_4));
        }
        if (node.threats != null) {
            detailBody.addView(Ui.caption(activity,
                    activity.getString(R.string.netmap_threats, node.threats), pal.muted),
                    Ui.block(activity, Luna.SPACE_4));
        }
        detailCard.setVisibility(View.VISIBLE);
    }

    private String stateWord(String state) {
        switch (state == null ? "" : state) {
            case "ok":
                return activity.getString(R.string.netmap_state_ok);
            case "warn":
                return activity.getString(R.string.netmap_state_warn);
            case "bad":
                return activity.getString(R.string.netmap_state_bad);
            case "off":
                return activity.getString(R.string.netmap_state_off);
            case "maintenance":
                return activity.getString(R.string.netmap_state_maintenance);
            default:
                return activity.getString(R.string.netmap_state_unknown);
        }
    }

    private String since(String iso) {
        if (iso == null || iso.isEmpty()) {
            return activity.getString(R.string.netmap_since_none);
        }
        return activity.getString(R.string.netmap_since, time(iso));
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
