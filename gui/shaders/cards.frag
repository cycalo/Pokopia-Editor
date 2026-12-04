layout(location = 0) in vec2 v_uv;
layout(location = 1) in vec3 v_pos;
layout(location = 2) flat in vec3 v_base;
layout(location = 3) flat in vec3 v_tint;

layout(binding = 6) uniform sampler2D atlas;
#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

void main() {
    if (v_base.y > f.groundCol.w + 0.001)
        discard;
    vec4 t = texture(atlas, v_uv);
    if (t.a < 0.5)
        discard;
    // light the card as if it faced up and towards the viewer
    vec3 toCam = f.camPos.xyz - v_pos;
    vec3 n = normalize(vec3(0.0, 1.0, 0.0) + normalize(vec3(toCam.x, 0.0, toCam.z)) * 0.9);
    vec3 col = lit(t.rgb * v_tint, v_pos, n, 1.0);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
