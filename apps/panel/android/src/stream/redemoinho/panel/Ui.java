package stream.redemoinho.panel;

import android.content.Context;
import android.graphics.Insets;
import android.graphics.Paint;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.LinearLayout;
import android.widget.TextView;
import stream.redemoinho.luna.Luna;

/**
 * Peças de tela comuns, só com os papéis, espaços e raios do artefato gerado (Luna).
 *
 * Nada de cor, tamanho, espaço ou raio literal no app: o desenho vem do tema. As telas chamam um
 * papel por nome (`display`, `heading`, `title`, `body`, `label`, `caption`, `state`, `metric`) e
 * nunca montam tamanho, peso ou entrelinha no lugar.
 */
final class Ui {

    static final int MATCH = LinearLayout.LayoutParams.MATCH_PARENT;
    static final int WRAP = LinearLayout.LayoutParams.WRAP_CONTENT;

    /** Marca de estado: o ponto acompanha a palavra, porque estado nunca é só cor. */
    static final String DOT = "● ";

    private Ui() {}

    static int dp(Context context, int value) {
        return Luna.dp(context, value);
    }

    /**
     * Alvo 35: o Android desenha o app atrás das barras do sistema. O recuo vem daqui, com a cor
     * de fundo do tema; no Android 10 (29) as barras continuam separadas e nada muda.
     */
    static void fitSystemBars(View root) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            return;
        }
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets bars = insets.getInsets(
                    WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
    }

    private static TextView role(Context context, CharSequence value, int size, int weight,
            float lineHeight, int color) {
        TextView view = new TextView(context);
        view.setText(value);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, size);
        view.setTypeface(Luna.typeface(weight));
        view.setTextColor(color);
        view.setLineSpacing(0f, lineHeight);
        return view;
    }

    static TextView display(Context context, CharSequence value, int color) {
        return role(context, value, Luna.DISPLAY_SIZE, Luna.DISPLAY_WEIGHT,
                Luna.DISPLAY_LINE_HEIGHT, color);
    }

    static TextView heading(Context context, CharSequence value, int color) {
        return role(context, value, Luna.HEADING_SIZE, Luna.HEADING_WEIGHT,
                Luna.HEADING_LINE_HEIGHT, color);
    }

    static TextView title(Context context, CharSequence value, int color) {
        return role(context, value, Luna.TITLE_SIZE, Luna.TITLE_WEIGHT,
                Luna.TITLE_LINE_HEIGHT, color);
    }

    static TextView body(Context context, CharSequence value, int color) {
        return role(context, value, Luna.BODY_SIZE, Luna.BODY_WEIGHT,
                Luna.BODY_LINE_HEIGHT, color);
    }

    static TextView caption(Context context, CharSequence value, int color) {
        return role(context, value, Luna.CAPTION_SIZE, Luna.CAPTION_WEIGHT,
                Luna.CAPTION_LINE_HEIGHT, color);
    }

    /** Rótulo de seção: caixa alta, tracking e peso do papel `label`. */
    static TextView label(Context context, CharSequence value, int color) {
        TextView view = role(context, value, Luna.LABEL_SIZE, Luna.LABEL_WEIGHT,
                Luna.LABEL_LINE_HEIGHT, color);
        view.setAllCaps(true);
        view.setLetterSpacing(Luna.LABEL_TRACKING);
        return view;
    }

    /** Estado sem ponto; use {@link #DOT} quando a palavra vier sozinha. */
    static TextView state(Context context, CharSequence value, int color) {
        return role(context, value, Luna.STATE_SIZE, Luna.STATE_WEIGHT,
                Luna.STATE_LINE_HEIGHT, color);
    }

    static TextView metric(Context context, CharSequence value, int color) {
        return role(context, value, Luna.METRIC_SIZE, Luna.METRIC_WEIGHT,
                Luna.METRIC_LINE_HEIGHT, color);
    }

    /** Texto do Canvas no papel de corpo: o desenho não repete tamanho nem fonte. */
    static void canvasBody(Paint paint, Context context) {
        paint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP,
                Luna.BODY_SIZE, context.getResources().getDisplayMetrics()));
        paint.setTypeface(Luna.typeface(Luna.BODY_WEIGHT));
    }

    /** Símbolo de estado do Canvas no papel de estado. */
    static void canvasState(Paint paint, Context context) {
        paint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP,
                Luna.STATE_SIZE, context.getResources().getDisplayMetrics()));
        paint.setTypeface(Luna.typeface(Luna.STATE_WEIGHT));
    }

    /** Halo de leitura do rótulo: mesma fonte do texto, só o traço de fundo. */
    static void canvasHalo(Paint halo, Paint text) {
        halo.setTextSize(text.getTextSize());
        halo.setTypeface(text.getTypeface());
    }

    /** Papel `display` em CSS, para a página offline da WebView não repetir tamanho nem fonte. */
    static String displayCss() {
        return "font:" + Luna.DISPLAY_SIZE + "px " + Luna.CSS_FAMILY
                + ";font-weight:" + Luna.DISPLAY_WEIGHT
                + ";line-height:" + Luna.DISPLAY_LINE_HEIGHT;
    }

    static LinearLayout column(Context context) {
        LinearLayout layout = new LinearLayout(context);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    static LinearLayout row(Context context) {
        LinearLayout layout = new LinearLayout(context);
        layout.setOrientation(LinearLayout.HORIZONTAL);
        layout.setGravity(Gravity.CENTER_VERTICAL);
        return layout;
    }

    /** Uma linha de lista com o alvo de toque mínimo, mesmo quando o conteúdo é só texto. */
    static LinearLayout line(Context context) {
        LinearLayout layout = row(context);
        int vertical = dp(context, Luna.SPACE_8);
        layout.setPadding(0, vertical, 0, vertical);
        layout.setMinimumHeight(dp(context, Luna.TOUCH_MIN));
        return layout;
    }

    static LinearLayout card(Context context) {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout layout = column(context);
        layout.setBackground(box(context, pal.surface, pal.line, Luna.RADIUS_CARD));
        int pad = dp(context, Luna.SPACE_16);
        layout.setPadding(pad, pad, pad, pad);
        return layout;
    }

    /** Caixa com borda: cartão, campo ou bloco de código, no raio do papel. */
    static GradientDrawable box(Context context, int fill, int stroke, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(context, radius));
        shape.setStroke(dp(context, Luna.BORDER), stroke);
        return shape;
    }

    /** Pílula chapada para o item selecionado da barra; sem sombra. */
    static GradientDrawable pill(Context context, int fill) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(context, Luna.RADIUS_CONTROL));
        return shape;
    }

    /** Ação principal: fundo `primary`, texto `onPrimary`, altura mínima de toque. */
    static TextView button(Context context, CharSequence value, View.OnClickListener click) {
        Luna.Palette pal = Luna.PALETTE;
        TextView view = role(context, value, Luna.BUTTON_SIZE, Luna.BUTTON_WEIGHT,
                Luna.BUTTON_LINE_HEIGHT, pal.onPrimary);
        view.setGravity(Gravity.CENTER);
        view.setBackground(pill(context, pal.primary));
        int horizontal = dp(context, Luna.SPACE_16);
        int vertical = dp(context, Luna.SPACE_12);
        view.setPadding(horizontal, vertical, horizontal, vertical);
        view.setMinHeight(dp(context, Luna.TOUCH_MIN));
        view.setClickable(true);
        view.setFocusable(true);
        view.setOnClickListener(click);
        return view;
    }

    /** Ação secundária: superfície com borda e texto de acento, ao lado ou abaixo da principal. */
    static TextView buttonSecondary(Context context, CharSequence value,
            View.OnClickListener click) {
        Luna.Palette pal = Luna.PALETTE;
        TextView view = role(context, value, Luna.BUTTON_SIZE, Luna.BUTTON_WEIGHT,
                Luna.BUTTON_LINE_HEIGHT, pal.accent);
        view.setGravity(Gravity.CENTER);
        view.setBackground(box(context, pal.elevated, pal.line, Luna.RADIUS_CONTROL));
        int horizontal = dp(context, Luna.SPACE_16);
        int vertical = dp(context, Luna.SPACE_12);
        view.setPadding(horizontal, vertical, horizontal, vertical);
        view.setMinHeight(dp(context, Luna.TOUCH_MIN));
        view.setClickable(true);
        view.setFocusable(true);
        view.setOnClickListener(click);
        return view;
    }

    /** Vazio: título e apoio centralizados, com respiro do topo e sem cartão extra. */
    static LinearLayout empty(Context context, CharSequence title, CharSequence body) {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout box = column(context);
        box.setGravity(Gravity.CENTER);
        int horizontal = dp(context, Luna.SPACE_16);
        int top = dp(context, Luna.SPACE_32);
        box.setPadding(horizontal, top, horizontal, horizontal);
        TextView heading = title(context, title, pal.text);
        heading.setGravity(Gravity.CENTER);
        box.addView(heading);
        TextView support = body(context, body, pal.muted);
        support.setGravity(Gravity.CENTER);
        box.addView(support, block(context, Luna.SPACE_8));
        return box;
    }

    static LinearLayout.LayoutParams block() {
        return new LinearLayout.LayoutParams(MATCH, WRAP);
    }

    static LinearLayout.LayoutParams block(Context context, int topSpace) {
        LinearLayout.LayoutParams params = block();
        params.topMargin = dp(context, topSpace);
        return params;
    }
}
