layout(location = 0) in vec3 v_pos;

layout(binding = 1) uniform sampler2D lut;
layout(binding = 2) uniform sampler2DArray tex;
layout(binding = 7) uniform sampler2D capLayer;   // cut layer: block id (r + g low bits), g bit 7 = cut through
#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

void main() {
    ivec2 c = ivec2(floor(v_pos.xz));
    vec2 t = texelFetch(capLayer, c, 0).rg * 255.0;
    uint lo = uint(t.x + 0.5);
    uint hi = uint(t.y + 0.5);
    if ((hi & 128u) == 0u)
        discard;
    uint bid = lo | ((hi & 7u) << 8);
    vec4 l = texelFetch(lut, ivec2(int(bid), 0), 0);
    float base = floor(l.r * 255.0 + 0.5) + floor(l.g * 255.0 + 0.5) * 256.0;
    vec3 albedo = texture(tex, vec3(fract(v_pos.xz), base)).rgb;
    // the cut surface: darker, with a thin line around each block
    vec2 e = min(fract(v_pos.xz), 1.0 - fract(v_pos.xz));
    float edge = smoothstep(0.0, 0.05, min(e.x, e.y));
    albedo *= mix(0.42, 0.6, edge);
    vec3 col = lit(albedo, v_pos, vec3(0.0, 1.0, 0.0), 1.0);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
