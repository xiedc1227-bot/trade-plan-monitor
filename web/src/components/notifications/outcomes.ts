const states: Record<string, string> = {
  PENDING: "待投递", CLAIMED: "已领取", IN_FLIGHT: "发送中", HOLD: "已暂停", RETRY_WAIT: "等待重试",
  SENT: "已发送", FAILED: "失败", SUPPRESSED: "已抑制", UNKNOWN: "结果未知",
};

const reasons: Record<string, string> = {
  ACCEPTED: "渠道已受理", PENDING: "等待后台处理", CLAIMED: "正在核验发送条件", IN_FLIGHT: "等待渠道回执",
  ACKNOWLEDGED: "提醒已确认", REPLACED: "提醒已被替代", EXPIRED: "提醒已过期", REVOKED: "提醒已撤销",
  ADMISSION_UNAVAILABLE: "暂时无法核验投递条件", ADMISSION_DENIED: "未获得明确投递许可",
  DESTINATION_CHANGED: "收件范围已变更", DESTINATION_UNAVAILABLE: "无法核验收件范围",
  DISABLED: "投递已停用", TARGET_DISABLED: "目标已停用", EXTERNAL_DISABLED: "外发已关闭",
  TARGET_CHANGED: "目标配置已更新", SUBSCRIPTION_CHANGED: "订阅范围已变更",
  STOPPING: "服务正在停止", GENERATION_CHANGED: "监控进程已切换", GENERATION_UNAVAILABLE: "监控进程尚未就绪",
  INTERRUPTED: "投递中断，需人工核对", TRANSPORT_UNKNOWN: "无法确认渠道是否受理",
  LEASE_EXPIRED: "任务等待重新领取", MANUAL_RETRY: "已提交人工重试", RATE_LIMITED: "渠道限流",
  CONNECT_FAILED: "连接失败", AUTH_FAILED: "渠道认证失败", RECIPIENT_REJECTED: "收件人被拒绝",
  UNSAFE_REDIRECT: "已阻止重定向", REMOTE_REJECTED: "渠道拒绝受理", INVALID_RESPONSE: "无法识别回执",
  TIMEOUT: "等待回执超时", TRANSPORT_ERROR: "传输异常", CHANNEL_UNAVAILABLE: "渠道不可用",
  TEMPORARILY_UNAVAILABLE: "渠道暂时不可用",
};

export function outcome(row: { status: string; reasonCode: string }) {
  const status = Object.hasOwn(states, row.status) ? states[row.status] : "待核验";
  const reason = Object.hasOwn(reasons, row.reasonCode) ? reasons[row.reasonCode] : "请核对本地投递状态";
  return status + " · " + reason;
}

export function retryBlock(code: string) {
  return "暂不可人工重试 · " + (Object.hasOwn(reasons, code) ? reasons[code] : "请核对本地投递状态");
}
