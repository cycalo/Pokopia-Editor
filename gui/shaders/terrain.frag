layout(location = 0) in vec3 v_uvl;
layout(location = 1) in vec3 v_normal;
layout(location = 2) in float v_ao;
layout(location = 3) in vec3 v_pos;
layout(location = 4) in float v_shade;

layout(binding = 2) uniform sampler2DArray tex;
#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

void main() {
    if (v_pos.y > f.groundCol.w + 0.001)
        discard;
    vec3 albedo = texture(tex, v_uvl).rgb * v_shade;
    vec3 col = lit(albedo, v_pos, normalize(v_normal), v_ao);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
