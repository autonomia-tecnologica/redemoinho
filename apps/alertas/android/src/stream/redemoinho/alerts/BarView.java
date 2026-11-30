package stream.redemoinho.alerts;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.View;

/** Barra de porcentagem com cantos arredondados: trilho e preenchimento (a cor vem do estado). */
final class BarView extends View {
    private final Paint trilho = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint cheio = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float fracao;

    BarView(Context c, int corTrilho) {
        super(c);
        trilho.setColor(corTrilho);
        cheio.setStyle(Paint.Style.FILL);
    }

    /** fracao de 0 a 1; a barra nunca some por completo quando há valor (pelo menos o raio). */
    void set(double pct, int cor) {
        fracao = (float) Math.max(0, Math.min(1, pct / 100.0));
        cheio.setColor(cor);
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        float w = getWidth(), h = getHeight();
        float raio = h / 2f;
        canvas.drawRoundRect(new RectF(0, 0, w, h), raio, raio, trilho);
        if (fracao > 0) {
            float fim = Math.max(h, w * fracao);
            canvas.drawRoundRect(new RectF(0, 0, fim, h), raio, raio, cheio);
        }
    }
}
