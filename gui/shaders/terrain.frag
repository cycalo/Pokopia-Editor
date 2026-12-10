layout(location = 0) in vec3 v_uvl;
layout(location = 1) in vec3 v_normal;
layout(location = 2) in float v_ao;
layout(location = 3) in vec3 v_pos;
layout(location = 4) in float v_shade;
layout(location = 5) in vec4 v_paint;

layout(binding = 2) uniform sampler2DArray tex;
#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

void main() {
    if (v_pos.y > f.groundCol.w + 0.001)
        discard;
    vec3 albedo = texture(tex, v_uvl).rgb;
    if (v_paint.a > 0.0) {
        // painted: the paint colour, lighter and darker where the block's own texture is
        float lum = dot(albedo, vec3(0.2126, 0.7152, 0.0722));
        albedo = v_paint.rgb * clamp(lum / v_paint.a, 0.35, 1.6);
    }
    albedo *= v_shade;
    vec3 col = lit(albedo, v_pos, normalize(v_normal), v_ao);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
