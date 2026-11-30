package stream.redemoinho.alerts;

import android.content.Context;
import android.content.res.Configuration;

/** Cores da tela: tema claro e escuro do sistema. Estado em verde, âmbar e vermelho sóbrios, com contraste. */
final class Theme {
    private Theme() {}

    static final class Palette {
        final int bg, card, text, muted, track, ok, warn, bad;

        Palette(int bg, int card, int text, int muted, int track, int ok, int warn, int bad) {
            this.bg = bg;
            this.card = card;
            this.text = text;
            this.muted = muted;
            this.track = track;
            this.ok = ok;
            this.warn = warn;
            this.bad = bad;
        }
    }

    // Claro: texto sobre branco com contraste de 5:1 ou mais nas cores de estado.
    static final Palette LIGHT = new Palette(
            0xFFF5F5F4, 0xFFFFFFFF, 0xFF1C1917, 0xFF57534E, 0xFFE7E5E4,
            0xFF15803D, 0xFFB45309, 0xFFB91C1C);
    // Escuro: estados mais claros sobre cartão quase preto.
    static final Palette DARK = new Palette(
            0xFF0C0A09, 0xFF1C1917, 0xFFF5F5F4, 0xFFA8A29E, 0xFF3F3B38,
            0xFF4ADE80, 0xFFFBBF24, 0xFFF87171);

    static Palette of(Context c) {
        return isDark(c) ? DARK : LIGHT;
    }

    static boolean isDark(Context c) {
        return (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
    }
}
