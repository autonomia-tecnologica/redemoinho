package stream.redemoinho.painel;

import android.content.Context;
import android.graphics.Insets;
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
 * Peças de tela comuns, só com as medidas e cores do artefato gerado (Luna).
 *
 * Nada de cor, tamanho, espaço ou raio literal no app: o desenho vem do tema.
 */
final class Ui {

    static final int MATCH = LinearLayout.LayoutParams.MATCH_PARENT;
    static final int WRAP = LinearLayout.LayoutParams.WRAP_CONTENT;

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

    static TextView text(Context context, CharSequence value, int size, int weight, int color) {
        TextView view = new TextView(context);
        view.setText(value);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, size);
        view.setTypeface(Luna.typeface(weight));
        view.setTextColor(color);
        view.setLineSpacing(0f, Luna.BASE_LINE_HEIGHT);
        return view;
    }

    static TextView label(Context context, CharSequence value, int color) {
        TextView view = text(context, value, Luna.SECTION_SIZE, Luna.SECTION_WEIGHT, color);
        view.setLetterSpacing(Luna.SECTION_TRACKING);
        return view;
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

    static LinearLayout card(Context context) {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout layout = column(context);
        layout.setBackground(outlined(context, pal.surface, pal.line));
        int pad = dp(context, Luna.SPACE_16);
        layout.setPadding(pad, pad, pad, pad);
        return layout;
    }

    static GradientDrawable outlined(Context context, int fill, int stroke) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(context, Luna.RADIUS_CARD));
        shape.setStroke(dp(context, Luna.BORDER), stroke);
        return shape;
    }

    static TextView button(Context context, CharSequence value, View.OnClickListener click) {
        Luna.Palette pal = Luna.PALETTE;
        TextView view = text(context, value, Luna.BUTTON_SIZE, Luna.BUTTON_WEIGHT, pal.accent);
        view.setGravity(Gravity.CENTER);
        view.setBackground(outlined(context, pal.elevated, pal.line));
        int pad = dp(context, Luna.SPACE_12);
        view.setPadding(pad, pad, pad, pad);
        view.setMinHeight(dp(context, Luna.TOUCH_MIN));
        view.setClickable(true);
        view.setFocusable(true);
        view.setOnClickListener(click);
        return view;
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
