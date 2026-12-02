// Block faces seen from the sun, for the shadow map (depth only).
layout(location = 0) in uint a_rec;
layout(location = 1) in uint a_info;

void main() {
    uint dir = (a_rec >> 17) & 7u;
    vec3 cell = recordCell(a_rec);
    int k = ORDER[REVERSED[dir] + gl_VertexIndex];
    float a = (k == 1 || k == 2) ? 1.0 : 0.0;
    float b = (k >= 2) ? 1.0 : 0.0;
    vec3 pos = cell + max(NORMALS[dir], vec3(0.0)) + a * TAN1[dir] + b * TAN2[dir];
    gl_Position = f.lightViewProj * vec4(pos, 1.0);
    if (cell.y > f.groundCol.w - 0.5)       // above the look-inside height: casts no shadow
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}
