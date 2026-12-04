layout(location = 0) in vec3 v_pos;
layout(location = 1) flat in float v_floor;

layout(binding = 1) uniform sampler2D lut;
layout(binding = 4) uniform sampler2D heights;   // ground height of each column of the zone, 255 = no island data

layout(location = 0) out vec4 fragColor;

void main() {
    // inside the zone the island draws its own sea where it has data
    if (v_pos.x >= 0.0 && v_pos.z >= 0.0 && v_pos.x < f.extra.z && v_pos.z < f.extra.w
            && texelFetch(heights, ivec2(v_pos.xz), 0).r < 0.999)
        discard;
    if (v_floor > 0.5) {
        vec3 sand = vec3(0.10, 0.16, 0.20);
        fragColor = vec4(finish(withFog(sand * (0.6 + 0.4 * noise2(v_pos.xz * 0.35)), v_pos)), 1.0);
        return;
    }
    vec3 V = normalize(f.camPos.xyz - v_pos);
    vec3 n = waveNormal(v_pos.xz, f.camPos.w * f.zone.w);
    vec3 shallow = pow(texelFetch(lut, ivec2(389, 1), 0).rgb, vec3(2.2));
    vec3 deep = pow(texelFetch(lut, ivec2(389, 2), 0).rgb, vec3(2.2));
    // a shallow shelf around the island data that drops off into the deep sea
    vec2 out2 = max(max(-v_pos.xz, v_pos.xz - f.extra.zw), vec2(0.0));
    float depth = mix(7.0, 40.0, smoothstep(0.0, 260.0, length(out2) + 40.0 * (noise2(v_pos.xz * 0.02) - 0.5)));
    shadeWater(v_pos, n, V, depth, shallow, deep, 0.0, fragColor);
    fragColor.a = 1.0;
}
