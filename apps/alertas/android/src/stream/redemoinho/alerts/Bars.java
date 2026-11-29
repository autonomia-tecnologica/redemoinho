package stream.redemoinho.alerts;

import android.graphics.Insets;
import android.view.View;
import android.view.WindowInsets;

/** Android 15 (alvo 35) desenha atrás das barras do sistema: a tela soma o espaço delas ao padding. */
final class Bars {
    private Bars() {}

    static void fit(View v) {
        final int l = v.getPaddingLeft(), t = v.getPaddingTop(), r = v.getPaddingRight(), b = v.getPaddingBottom();
        v.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            view.setPadding(l + bars.left, t + bars.top, r + bars.right, b + bars.bottom);
            return WindowInsets.CONSUMED;
        });
    }
}
