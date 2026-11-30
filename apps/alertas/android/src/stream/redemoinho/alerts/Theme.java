package stream.redemoinho.alerts;

import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Typeface;

/**
 * Paleta, escala e grade da interface (fonte única: brand/tokens.json, ). Tema claro e escuro do
 * sistema; a fonte da UI é Google Sans, com o sans do aparelho (Roboto/SamsungOne) no lugar quando a
 * família não existe (). Os estados ficam em verde, âmbar e vermelho sóbrios, com contraste.
 */
final class Theme {
    private Theme() {}

    // Família da UI no Android (): Google Sans, do sistema; sem TTF embarcado.
    static final String FAMILY = "Google Sans";

    // Escala tipográfica (sp) e pesos: a mesma do portal (). display/título no maior peso do
    // conjunto, apoio e corpo em regular; nada de tudo-em-negrito.
    static final int BASE_SIZE = 16;
    static final float BASE_LINE_HEIGHT = 1.4f;
    static final int DISPLAY_SIZE = 24;
    static final int DISPLAY_WEIGHT = 600;
    static final int TITLE_SIZE = 17;
    static final int TITLE_WEIGHT = 500;
    static final int BODY_SIZE = 15;
    static final int BODY_WEIGHT = 400;
    static final int LABEL_SIZE = 12;
    static final int LABEL_WEIGHT = 600;
    static final float LABEL_TRACKING = 0.08f;
    static final int CAPTION_SIZE = 13;
    static final int CAPTION_WEIGHT = 400;
    static final int STATE_SIZE = 13;
    static final int STATE_WEIGHT = 500;
    static final int METRIC_SIZE = 22;
    static final int METRIC_WEIGHT = 500;
    static final int BUTTON_SIZE = 15;
    static final int BUTTON_WEIGHT = 500;

    // Grade (dp): o mesmo 4/8/12/16/20/24/32 do portal.
    static final int SPACE_4 = 4;
    static final int SPACE_8 = 8;
    static final int SPACE_12 = 12;
    static final int SPACE_16 = 16;
    static final int SPACE_20 = 20;
    static final int SPACE_24 = 24;
    static final int SPACE_32 = 32;

    // Formas: 12 no botão e no campo, 16 no cartão; barra de 6 dp.
    static final int RADIUS_CONTROL = 12;
    static final int RADIUS_CARD = 16;
    static final int BAR_HEIGHT = 6;

    static final class Palette {
        final int bg, surface, text, muted, line, track, hover, active;
        final int accent, onAccent, primary, onPrimary, glow, ok, warn, bad;

        Palette(int bg, int surface, int text, int muted, int line, int track, int hover, int active,
                int accent, int onAccent, int primary, int onPrimary, int glow, int ok, int warn, int bad) {
            this.bg = bg;
            this.surface = surface;
            this.text = text;
            this.muted = muted;
            this.line = line;
            this.track = track;
            this.hover = hover;
            this.active = active;
            this.accent = accent;
            this.onAccent = onAccent;
            this.primary = primary;
            this.onPrimary = onPrimary;
            this.glow = glow;
            this.ok = ok;
            this.warn = warn;
            this.bad = bad;
        }
    }

    // Claro: texto e apoio acima de 4,5:1 sobre fundo, cartão e realce. O apoio é #546874 (e não o
    // #5b6f7d da sugestão) para manter o contraste sobre o azul-claro do item ativo.
    static final Palette LIGHT = new Palette(
            0xFFF3F8FB, 0xFFFFFFFF, 0xFF0F2230, 0xFF546874, 0xFFCFDDE6, 0xFFDBE6EE, 0xFFE9F1F6, 0xFFDCEBF4,
            0xFF1D5F8A, 0xFFE6F3FA, 0xFF1D5F8A, 0xFFE6F3FA, 0xFF8FD0F0, 0xFF15803D, 0xFFB45309, 0xFFB91C1C);
    // Escuro: fundo navy-deep, cartão navy, texto e apoio claros; o mesmo azul preenchido com texto moon.
    static final Palette DARK = new Palette(
            0xFF08161F, 0xFF102A3A, 0xFFE6F3FA, 0xFF94AEBF, 0xFF274B60, 0xFF1C3B4D, 0xFF143344, 0xFF1B4156,
            0xFF8FD0F0, 0xFF061B31, 0xFF1D5F8A, 0xFFE6F3FA, 0xFF8FD0F0, 0xFF4ADE80, 0xFFFBBF24, 0xFFF87171);

    static Palette of(Context c) {
        return isDark(c) ? DARK : LIGHT;
    }

    static boolean isDark(Context c) {
        return (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
    }

    /** O peso pedido na Google Sans; sem a família, cai explicitamente no sans do sistema. */
    static Typeface typeface(int weight) {
        Typeface face = Typeface.create(FAMILY, weight);
        return face != null ? face : Typeface.create(Typeface.SANS_SERIF, weight);
    }

    static int dp(Context c, int v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }
}
