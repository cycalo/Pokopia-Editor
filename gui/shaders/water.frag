layout(location = 0) in vec3 v_pos;
layout(location = 1) in vec3 v_normal;
layout(location = 2) flat in vec3 v_shallow;
layout(location = 3) flat in vec3 v_deep;
layout(location = 4) flat in float v_top;

layout(binding = 4) uniform sampler2D heights;   // ground height under each column of the zone (r * 255)

layout(location = 0) out vec4 fragColor;

void main() {
    if (v_pos.y > f.groundCol.w + 1.001)
        discard;
    vec3 V = normalize(f.camPos.xyz - v_pos);
    ivec2 hs = textureSize(heights, 0);
    ivec2 hc = clamp(ivec2(floor(v_pos.xz)), ivec2(0), hs - 1);
    float g = texelFetch(heights, hc, 0).r * 255.0;
    float depth = g > 254.5 ? 30.0 : max(v_pos.y - (g + 1.0), 0.0);
    vec3 n = normalize(v_normal);
    if (v_top > 0.5)
        n = waveNormal(v_pos.xz, f.camPos.w * f.zone.w);
    shadeWater(v_pos, n, V, depth, v_shallow, v_deep, v_top, fragColor);
}
