import json
import urllib.request

url = "http://localhost:9000/analyze"
data = {
    "data": [0.1, 0.2, 0.3, 0.2, 0.1, -0.1, -0.2, -0.3, -0.2, -0.1],
    "sample_rate": 25600
}

req = urllib.request.Request(
    url,
    data=json.dumps(data).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)

with urllib.request.urlopen(req) as response:
    print("状态码:", response.getcode())
    print("响应数据:", json.loads(response.read()))