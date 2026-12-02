layout(location = 0) in vec3 v_pos;
layout(location = 1) in vec3 v_normal;
layout(location = 2) in vec2 v_uv;
layout(location = 3) flat in float v_layer;
layout(location = 4) flat in vec3 v_base;
layout(location = 5) flat in vec3 v_tint;

layout(binding = 5) uniform sampler2DArray modelTex;
#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

void main() {
    if (v_base.y > f.groundCol.w + 0.001)
        discard;
    vec4 t = texture(modelTex, vec3(v_uv, v_layer));
    if (t.a < 0.5)
        discard;
    vec3 n = normalize(v_normal);
    if (dot(n, f.camPos.xyz - v_pos) < 0.0)      // leaves and thin parts are seen from both sides
        n = -n;
    vec3 col = lit(t.rgb * v_tint, v_pos, n, 1.0);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
