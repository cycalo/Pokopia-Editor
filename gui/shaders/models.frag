layout(location = 0) in vec3 v_pos;
layout(location = 1) in vec3 v_normal;
layout(location = 2) in vec2 v_uv;
layout(location = 3) flat in vec3 v_layer;
layout(location = 4) flat in vec3 v_base;
layout(location = 5) flat in vec3 v_tint;
layout(location = 6) flat in vec4 v_paint1;
layout(location = 7) flat in vec4 v_paint2;
layout(location = 8) flat in vec4 v_paint3;

layout(binding = 5) uniform sampler2DArray modelTex;
#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

// a paint colour (sRGB) shaded by the mask's own shading value (sRGB, about 0.85 on a plain surface), as linear colour
vec3 painted(vec3 colour, float shade) {
    return pow(colour * clamp(shade / 0.85, 0.0, 1.15), vec3(2.2));
}

// dyed items: the paint mask splits the model into parts (pokopia_models.py); each painted part takes its colour
vec3 paint(vec3 albedo) {
    if (v_layer.y < 0.5 && v_paint1.a > 0.3 && v_paint1.a < 0.7) {
        // a model without a mask (gui/models3d.py WHOLE): the paint covers all of it, the texture shades it
        float lum = pow(dot(albedo, vec3(0.2126, 0.7152, 0.0722)), 1.0 / 2.2);
        return painted(v_paint1.rgb, 0.55 + 0.5 * lum);
    }
    if (v_layer.y < 0.5 || v_paint1.a + v_paint2.a + v_paint3.a < 0.5)
        return albedo;
    vec4 m = texture(modelTex, vec3(v_uv, v_layer.y));
    vec3 g = pow(m.rgb, vec3(1.0 / 2.2));          // the texture array is sRGB; the mask is plain data
    float w1 = smoothstep(0.3, 0.7, g.g);
    float w2 = smoothstep(0.3, 0.7, m.a) * (1.0 - w1);
    float w3 = v_layer.z > 2.5 ? max(1.0 - w1 - w2, 0.0) : 0.0;
    float own = pow(dot(albedo, vec3(0.2126, 0.7152, 0.0722)), 1.0 / 2.2);
    vec3 col = albedo;
    col = mix(col, painted(v_paint1.rgb, g.r), w1 * v_paint1.a);
    col = mix(col, painted(v_paint2.rgb, g.b), w2 * v_paint2.a);
    col = mix(col, painted(v_paint3.rgb, 0.6 + 0.3 * own), w3 * v_paint3.a);   // no shading channel: soften own
    return col;
}

void main() {
    if (v_base.y > f.groundCol.w + 0.001)
        discard;
    vec4 t = texture(modelTex, vec3(v_uv, v_layer.x));
    if (t.a < 0.5)
        discard;
    vec3 n = normalize(v_normal);
    if (dot(n, f.camPos.xyz - v_pos) < 0.0)      // leaves and thin parts are seen from both sides
        n = -n;
    vec3 col = lit(paint(t.rgb) * v_tint, v_pos, n, 1.0);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
