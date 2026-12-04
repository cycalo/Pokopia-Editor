// Sun shadows and the shared lighting of blocks and objects (fragment shaders: #include "lighting.glsl").
layout(binding = 3) uniform sampler2DShadow shadowMap;

float sunShadow(vec3 pos, vec3 n) {
    if (f.sunDir.w <= 0.0)
        return 1.0;
    vec3 sc = shadowCoord(pos + n * 0.06);
    if (sc.x <= 0.0 || sc.x >= 1.0 || sc.y <= 0.0 || sc.y >= 1.0 || sc.z >= 1.0)
        return 1.0;
    float s = 0.0;
    float d = f.extra.x * 1.2;
    for (int y = -1; y <= 1; ++y)
        for (int x = -1; x <= 1; ++x)
            s += texture(shadowMap, vec3(sc.xy + vec2(float(x), float(y)) * d, sc.z - 0.0004));
    return mix(1.0, s / 9.0, f.sunDir.w);
}

// albedo lit by the sun (with shadows), the sky above and the ground below; ao darkens the sky light
vec3 lit(vec3 albedo, vec3 pos, vec3 n, float ao) {
    float ndl = max(dot(n, f.sunDir.xyz), 0.0);
    float sh = ndl > 0.0 ? sunShadow(pos, n) : 0.0;
    vec3 amb = mix(f.groundCol.rgb, f.skyTop.rgb, n.y * 0.5 + 0.5) * f.skyTop.w;
    float facing = n.y > 0.5 ? 1.0 : (n.y < -0.5 ? 0.55 : (abs(n.x) > 0.5 ? 0.82 : 0.7));
    return albedo * (f.sunColor.rgb * ndl * sh + amb * facing * ao) * mix(1.0, ao, 0.55);
}
