"""手动物流渠道：零外部依赖的兜底实现。

存在意义
-------
1. 让"没有轨迹服务 / 额度耗尽 / 服务商故障"时发货链路仍然可用（降级目标）；
2. 作为契约层的最小实现，验证"新增 provider 不改上层"这一不变量。

能力：只提供轨迹链接模板渲染，不注册单号、不拉取轨迹、不收回调。
"""

from __future__ import annotations

from forge.application.services.payment_spec import CredentialField
from forge.application.services.shipping.contracts import (
    ProbeResult,
    ProviderContext,
    ProviderSpec,
    ShippingCapabilities,
    ShippingProvider,
)

DEFAULT_URL_TEMPLATE = "https://t.17track.net/zh-cn#nums={tracking_number}"


class ManualProvider(ShippingProvider):
    """人工发货：单号与承运商由运营填写，轨迹靠链接跳转第三方页面查看。"""

    code = "manual"
    kind = "manual"
    capabilities = ShippingCapabilities()
    spec = ProviderSpec(
        code="manual",
        name="手动发货",
        kind="manual",
        description="运营手工录入单号与承运商，不调用任何外部接口，不产生费用。",
        fields=(
            CredentialField(
                key="tracking_url_template",
                label="轨迹链接模板",
                type="text",
                placeholder=DEFAULT_URL_TEMPLATE,
                help_text="支持占位符 {tracking_number} 与 {carrier}；留空则不生成轨迹链接。",
            ),
        ),
        configured_when=(),
        order=10,
    )

    async def probe(self, ctx: ProviderContext) -> ProbeResult:
        return ProbeResult(ok=True, message="manual provider requires no credentials")


PROVIDER = ManualProvider()
