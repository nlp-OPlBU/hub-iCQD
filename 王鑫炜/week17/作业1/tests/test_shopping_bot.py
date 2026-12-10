from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from shopping_bot import CRITERIA, Settings, ServiceError, ShoppingBot


class ShoppingBotTests(unittest.TestCase):
    def test_four_agents_and_non_shopping(self):
        examples = {
            "pre_sale": ("这款鞋有 42 码吗？", "售前"),
            "after_sale": ("鞋底开胶能修吗？", "售后"),
            "logistics": ("签收了但没收到货。", "物流"),
            "return_exchange": ("快递没到，我要退款。", "退换货"),
            "non_shopping": ("解释一下二分查找。", None),
        }
        for intent, (question, agent_name) in examples.items():
            with self.subTest(intent=intent), patch("shopping_bot.urlopen") as urlopen:
                responses = [BytesIO(json.dumps({"answers": {"intent": {"choice": intent}}}).encode())]
                if agent_name:
                    responses.append(BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}'))
                urlopen.side_effect = responses
                settings = Settings(api_key="test-key")
                result = ShoppingBot(settings).answer(question)

                self.assertEqual(result, (intent, "ok" if agent_name else "不知道"))
                self.assertEqual(urlopen.call_count, 2 if agent_name else 1)
                request = urlopen.call_args_list[0].args[0]
                self.assertEqual(request.full_url, settings.decision_url)
                self.assertEqual(request.method, "POST")
                body = json.loads(request.data)
                self.assertEqual(body["model"], "decision-model")
                self.assertEqual(body["questions"]["intent"]["criteria"], CRITERIA)
                self.assertEqual(body["state"]["当前问题"], question)
                if agent_name:
                    chat_request = urlopen.call_args_list[1].args[0]
                    self.assertEqual(chat_request.full_url, settings.chat_url)
                    self.assertIn(f"{agent_name} Agent", json.loads(chat_request.data)["messages"][0]["content"])

    @patch("shopping_bot.post_json")
    def test_followup_passes_last_shopping_turn(self, post_json):
        decision = {"answers": {"intent": {"choice": "pre_sale"}}}
        reply = {"choices": [{"message": {"content": "请给出商品链接。"}}]}
        post_json.side_effect = [decision, reply, decision, reply]
        bot = ShoppingBot(Settings(api_key="test-key"))
        bot.answer("这款跑鞋有 42 码吗？")
        bot.answer("那 43 码呢？")
        state = post_json.call_args_list[2].args[2]["state"]
        self.assertEqual(state["最近的购物对话"][0]["用户"], "这款跑鞋有 42 码吗？")

    @patch("shopping_bot.urlopen", side_effect=URLError("unavailable"))
    def test_service_failure_is_not_non_shopping(self, urlopen):
        with self.assertRaises(ServiceError):
            ShoppingBot(Settings(api_key="test-key")).answer("货到哪了？")
        self.assertEqual(urlopen.call_count, 1)


if __name__ == "__main__":
    unittest.main()
