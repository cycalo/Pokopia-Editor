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
        // painted: the game's shade, lighter and darker where the face's own texture is (against that face's
        // average, the smallest mip level), softened: bricks keep light mortar, smooth walls stay smooth
        const vec3 W = vec3(0.2126, 0.7152, 0.0722);
        float avg = max(dot(textureLod(tex, v_uvl, 8.0).rgb, W), 0.002);
        float d = clamp(mix(1.0, dot(albedo, W) / avg, v_paint.a), 0.45, 1.5);
        albedo = v_paint.rgb * d;
    }
    albedo *= v_shade;
    vec3 col = lit(albedo, v_pos, normalize(v_normal), v_ao);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
