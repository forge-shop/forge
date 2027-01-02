<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import {
  NAlert,
  NButton,
  NDataTable,
  NDrawer,
  NDrawerContent,
  NForm,
  NFormItem,
  NInput,
  NInputNumber,
  NPopconfirm,
  NSelect,
  NSpace,
  NSwitch,
  NTag
} from 'naive-ui';
import type { DataTableColumns } from 'naive-ui';
import { del, get, patch, post } from '@/service/api/helper';
import { usePermission } from '@/plugins/permission';

/**
 * 物流渠道管理（TM-12）。
 *
 * 页面不感知任何具体服务商：字段由后端按 provider 的 spec 下发，
 * 新增服务商（AfterShip / TrackingMore / 承运商直连）无需改动本页。
 * 密钥类字段只写不回显，占位符展示后端返回的脱敏值。
 */

interface ProviderField {
  key: string;
  label: string;
  type: string;
  required: boolean;
  placeholder?: string;
  options?: { label: string; value: string }[];
  help_text?: string;
  value?: string | number | null;
  is_set?: boolean;
  masked?: string;
}

interface Provider {
  id: string;
  code: string;
  name: string;
  kind: string;
  enabled: boolean;
  priority: number;
  config: Record<string, any>;
  fields: ProviderField[];
  capabilities?: Record<string, boolean>;
  quota_total?: number | null;
  quota_used?: number | null;
  quota_remain?: number | null;
  last_probe_at?: string | null;
  last_probe_ok?: boolean | null;
  last_probe_message?: string | null;
}

const { t } = useI18n();
const { can } = usePermission();

const loading = ref(false);
const saving = ref(false);
const probing = ref('');
const items = ref<Provider[]>([]);
const implementations = ref<any[]>([]);
const quotaWarnThreshold = ref(20);
const showDrawer = ref(false);
const editing = ref<Provider | null>(null);
const draft = ref<Record<string, any>>({});
const credentialDraft = ref<Record<string, string>>({});

const canManage = computed(() => can('shipments:manage'));

const quotaAlerts = computed(() =>
  items.value.filter(
    (row) => row.quota_remain !== null && row.quota_remain !== undefined && row.quota_remain <= quotaWarnThreshold.value
  )
);

const activeFields = computed<ProviderField[]>(() => editing.value?.fields || []);

async function fetch() {
  loading.value = true;
  try {
    const res: any = await get('/api/admin/v1/shipping-providers');
    items.value = res?.items || [];
    implementations.value = res?.implementations || [];
    quotaWarnThreshold.value = res?.quota_warning_threshold ?? 20;
  } catch (e: any) {
    window.$message?.error(e?.response?.data?.message || t('page.shippingProviders.loadFailed'));
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  const existing = new Set(items.value.map((row) => row.code));
  const candidate = implementations.value.find((item) => !existing.has(item.code));
  if (!candidate) {
    window.$message?.info(t('page.shippingProviders.allRegistered'));
    return;
  }
  editing.value = {
    id: '',
    code: candidate.code,
    name: candidate.name,
    kind: candidate.kind,
    enabled: false,
    priority: 100,
    config: {},
    fields: []
  } as Provider;
  draft.value = {};
  credentialDraft.value = {};
  showDrawer.value = true;
}

function openEdit(row: Provider) {
  editing.value = row;
  draft.value = {};
  credentialDraft.value = {};
  draft.value.name = row.name;
  draft.value.priority = row.priority;
  draft.value.enabled = row.enabled;
  for (const field of row.fields || []) {
    if (field.type === 'secret') {
      credentialDraft.value[field.key] = '';
    } else {
      draft.value[field.key] = field.value ?? '';
    }
  }
  showDrawer.value = true;
}

async function save() {
  if (!editing.value) return;
  saving.value = true;
  try {
    const credentials: Record<string, string> = {};
    const config: Record<string, any> = {};
    for (const field of activeFields.value) {
      if (field.type === 'secret') {
        const value = credentialDraft.value[field.key];
        if (value) credentials[field.key] = value;
      } else {
        config[field.key] = draft.value[field.key] ?? '';
      }
    }
    const payload: Record<string, any> = {
      name: draft.value.name,
      priority: draft.value.priority,
      enabled: draft.value.enabled,
      config
    };
    if (Object.keys(credentials).length) payload.credentials = credentials;

    if (editing.value.id) {
      await patch(`/api/admin/v1/shipping-providers/${encodeURIComponent(editing.value.code)}`, payload);
    } else {
      await post('/api/admin/v1/shipping-providers', { code: editing.value.code, ...payload });
    }
    window.$message?.success(t('page.shippingProviders.saved'));
    showDrawer.value = false;
    await fetch();
  } catch (e: any) {
    window.$message?.error(e?.response?.data?.message || t('page.shippingProviders.saveFailed'));
  } finally {
    saving.value = false;
  }
}

async function probe(row: Provider) {
  probing.value = row.code;
  try {
    const res: any = await post(`/api/admin/v1/shipping-providers/${encodeURIComponent(row.code)}/probe`);
    if (res?.ok) {
      window.$message?.success(t('page.shippingProviders.probeOk', { quota: res.quota_remain ?? '-' }));
    } else {
      window.$message?.warning(res?.message || t('page.shippingProviders.probeFailed'));
    }
    await fetch();
  } catch (e: any) {
    window.$message?.error(e?.response?.data?.message || t('page.shippingProviders.probeFailed'));
  } finally {
    probing.value = '';
  }
}

async function toggle(row: Provider, enabled: boolean) {
  try {
    await patch(`/api/admin/v1/shipping-providers/${encodeURIComponent(row.code)}`, { enabled });
    await fetch();
  } catch (e: any) {
    window.$message?.error(e?.response?.data?.message || t('page.shippingProviders.saveFailed'));
  }
}

async function disable(row: Provider) {
  try {
    await del(`/api/admin/v1/shipping-providers/${encodeURIComponent(row.code)}`);
    window.$message?.success(t('page.shippingProviders.disabled'));
    await fetch();
  } catch (e: any) {
    window.$message?.error(e?.response?.data?.message || t('page.shippingProviders.saveFailed'));
  }
}

function quotaText(row: Provider) {
  if (row.quota_remain === null || row.quota_remain === undefined) return '-';
  return `${row.quota_remain} / ${row.quota_total ?? '-'}`;
}

const columns: DataTableColumns<Provider> = [
  { title: t('page.shippingProviders.code'), key: 'code', width: 120 },
  { title: t('page.shippingProviders.name'), key: 'name' },
  { title: t('page.shippingProviders.kind'), key: 'kind', width: 110 },
  {
    title: t('page.shippingProviders.priority'),
    key: 'priority',
    width: 90
  },
  {
    title: t('common.status'),
    key: 'enabled',
    width: 110,
    render: (row) =>
      h(
        NTag,
        { type: row.enabled ? 'success' : 'default', size: 'small' },
        { default: () => (row.enabled ? t('page.shippingProviders.enabled') : t('page.shippingProviders.disabled')) }
      )
  },
  {
    title: t('page.shippingProviders.quota'),
    key: 'quota_remain',
    width: 130,
    render: (row) =>
      h(
        NTag,
        {
          size: 'small',
          type:
            row.quota_remain !== null && row.quota_remain !== undefined && row.quota_remain <= quotaWarnThreshold.value
              ? 'error'
              : 'default'
        },
        { default: () => quotaText(row) }
      )
  },
  {
    title: t('page.shippingProviders.lastProbe'),
    key: 'last_probe_at',
    width: 180,
    render: (row) =>
      row.last_probe_at
        ? `${new Date(row.last_probe_at).toLocaleString()} ${row.last_probe_ok ? 'OK' : 'FAIL'}`
        : '-'
  },
  {
    title: t('page.suppliers.actions'),
    key: 'actions',
    width: 260,
    render: (row) =>
      h(
        NSpace,
        { size: 4, align: 'center' },
        {
          default: () =>
            [
              canManage.value
                ? h(
                    NButton,
                    { size: 'small', onClick: () => openEdit(row) },
                    { default: () => t('common.edit') }
                  )
                : null,
              canManage.value
                ? h(
                    NButton,
                    {
                      size: 'small',
                      quaternary: true,
                      loading: probing.value === row.code,
                      onClick: () => probe(row)
                    },
                    { default: () => t('page.shippingProviders.probe') }
                  )
                : null,
              canManage.value
                ? h(
                    NSwitch,
                    {
                      size: 'small',
                      value: row.enabled,
                      onUpdateValue: (value: boolean) => toggle(row, value)
                    },
                    {}
                  )
                : null,
              canManage.value
                ? h(
                    NPopconfirm,
                    { onPositiveClick: () => disable(row) },
                    {
                      trigger: () =>
                        h(
                          NButton,
                          { size: 'small', quaternary: true, type: 'error' },
                          { default: () => t('page.shippingProviders.disable') }
                        ),
                      default: () => t('page.shippingProviders.disableConfirm')
                    }
                  )
                : null
            ].filter(Boolean)
        }
      )
  }
];

function rowKey(row: Provider) {
  return row.code;
}

onMounted(fetch);
</script>

<template>
  <div class="p-16px">
    <NAlert v-for="row in quotaAlerts" :key="row.code" type="warning" class="mb-12px">
      {{ t('page.shippingProviders.quotaWarning', { name: row.name, remain: row.quota_remain }) }}
    </NAlert>

    <NSpace justify="space-between" align="center" class="mb-12px">
      <div class="text-16px font-medium">{{ t('page.shippingProviders.title') }}</div>
      <NSpace>
        <NButton @click="fetch">{{ t('common.refresh') }}</NButton>
        <NButton v-if="canManage" type="primary" @click="openCreate">
          {{ t('page.shippingProviders.add') }}
        </NButton>
      </NSpace>
    </NSpace>

    <NDataTable
      :columns="columns"
      :data="items"
      :loading="loading"
      :row-key="rowKey"
      :bordered="false"
      size="small"
    />

    <NDrawer v-model:show="showDrawer" :width="520" placement="right">
      <NDrawerContent :title="editing?.name || t('page.shippingProviders.title')" closable>
        <NForm label-placement="top">
          <NFormItem :label="t('page.shippingProviders.name')">
            <NInput v-model:value="draft.name" />
          </NFormItem>
          <NFormItem :label="t('page.shippingProviders.priority')">
            <NInputNumber v-model:value="draft.priority" :min="1" :max="1000" class="w-full" />
          </NFormItem>
          <NFormItem :label="t('page.shippingProviders.enabled')">
            <NSwitch v-model:value="draft.enabled" />
          </NFormItem>

          <NFormItem v-for="field in activeFields" :key="field.key" :label="field.label">
            <NSpace vertical class="w-full">
              <NSelect
                v-if="field.type === 'select'"
                v-model:value="draft[field.key]"
                :options="field.options || []"
              />
              <NInput
                v-else-if="field.type === 'secret'"
                v-model:value="credentialDraft[field.key]"
                type="password"
                show-password-on="click"
                :placeholder="field.is_set ? field.masked : field.placeholder || ''"
              />
              <NInput v-else v-model:value="draft[field.key]" :placeholder="field.placeholder || ''" />
              <span v-if="field.help_text" class="text-12px opacity-60">{{ field.help_text }}</span>
            </NSpace>
          </NFormItem>
        </NForm>
        <template #footer>
          <NSpace>
            <NButton :loading="saving" type="primary" @click="save">{{ t('common.save') }}</NButton>
            <NButton @click="showDrawer = false">{{ t('common.cancel') }}</NButton>
          </NSpace>
        </template>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>