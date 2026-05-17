import requests

# 服务地址
url = "http://localhost:9000/analyze"

# 测试振动数据
# 把test_api.py里的data改成最简单的空数据或单条数据
data = {
    "data": [0.0],
    "sample_rate": 100
}

# 发送 POST 请求
response = requests.post(url, json=data)

# 打印结果
print("状态码:", response.status_code)
print("响应数据:", response.json())