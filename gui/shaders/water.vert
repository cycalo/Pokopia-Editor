// Liquid faces: the cell is squashed to its liquid level unless liquid continues above.
layout(location = 0) in uint a_rec;
layout(location = 1) in uint a_info;      // 1 when liquid is above | cell << 8

layout(binding = 1) uniform sampler2D lut;   // rows 1 and 2: shallow and deep colour of each liquid

layout(location = 0) out vec3 v_pos;
layout(location = 1) out vec3 v_normal;
layout(location = 2) flat out vec3 v_shallow;
layout(location = 3) flat out vec3 v_deep;
layout(location = 4) flat out float v_top;

void main() {
    uint dir = (a_rec >> 17) & 7u;
    vec3 cell = recordCell(a_rec);
    uint cv = a_info >> 8;
    uint bid = cv & 0x7FFu;
    float level = float((cv >> 11) & 31u);
    float h = (a_info & 1u) != 0u ? 1.0 : (level + 1.0) / 32.0;
    int k = ORDER[REVERSED[dir] + gl_VertexIndex];
    float a = (k == 1 || k == 2) ? 1.0 : 0.0;
    float b = (k >= 2) ? 1.0 : 0.0;
    vec3 p = max(NORMALS[dir], vec3(0.0)) + a * TAN1[dir] + b * TAN2[dir];
    p.y *= h;
    v_pos = cell + p;
    v_normal = NORMALS[dir];
    v_shallow = pow(texelFetch(lut, ivec2(int(bid), 1), 0).rgb, vec3(2.2));
    v_deep = pow(texelFetch(lut, ivec2(int(bid), 2), 0).rgb, vec3(2.2));
    v_top = dir == 2u ? 1.0 : 0.0;
    gl_Position = f.viewProj * vec4(v_pos, 1.0);
}
