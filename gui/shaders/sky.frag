layout(location = 0) in vec2 v_ndc;
layout(location = 0) out vec4 fragColor;

void main() {
    vec4 far = f.invViewProj * vec4(v_ndc, 1.0, 1.0);
    vec3 dir = normalize(far.xyz / far.w - f.camPos.xyz);
    vec3 c = skyColour(dir);
    // soft clouds on a high plane
    if (dir.y > 0.02) {
        vec2 p = dir.xz / dir.y * 0.9 + vec2(f.camPos.w * 0.004, f.camPos.w * 0.0015);
        float d = fbm2(p * 1.6);
        float cl = smoothstep(0.52, 0.78, d) * smoothstep(0.02, 0.25, dir.y);
        vec3 cc = mix(f.skyHorizon.rgb * 1.05, vec3(1.0), 0.75) * (0.75 + 0.35 * max(f.sunDir.y, 0.0));
        c = mix(c, cc, cl * 0.85);
    }
    fragColor = vec4(finish(c), 1.0);
}
