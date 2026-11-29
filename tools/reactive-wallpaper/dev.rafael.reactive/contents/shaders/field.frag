#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float time;
    vec2 mouse;
    vec2 res;
};

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

void main() {
    float aspect = res.x / res.y;
    vec2 p = qt_TexCoord0 * vec2(aspect, 1.0);
    vec2 m = mouse * vec2(aspect, 1.0);

    float cells = 46.0;
    vec2 g = p * cells;
    vec2 id = floor(g);
    vec3 col = vec3(0.0);

    // Check neighbours since dots get pushed across cell borders.
    for (int j = -2; j <= 2; j++) {
        for (int i = -2; i <= 2; i++) {
            vec2 cid = id + vec2(float(i), float(j));
            float h = hash(cid);
            vec2 c = (cid + 0.5) / cells;
            // Slow drift
            c += 0.006 * vec2(sin(time * 0.6 + h * 6.28), cos(time * 0.5 + h * 12.0));
            // Push away from the pointer
            vec2 d = c - m;
            float dist = length(d);
            float f = exp(-dist * dist * 55.0);
            c += normalize(d + 1e-5) * f * 0.045;
            float glow = f;
            float r = (0.0035 + 0.006 * h) * (1.0 + 2.2 * glow);
            float a = smoothstep(r, r * 0.2, length(p - c));
            vec3 base = mix(vec3(0.20, 0.75, 1.0), vec3(0.65, 0.35, 1.0), h);
            vec3 hot = vec3(1.0, 0.85, 0.95);
            col += a * mix(base * 0.55, hot, glow);
        }
    }
    // Soft halo around the pointer
    float halo = exp(-length(p - m) * length(p - m) * 30.0);
    col += vec3(0.25, 0.35, 0.9) * halo * 0.18;

    fragColor = vec4(col, 1.0) * qt_Opacity;
}
