import { useState } from 'react'
import {
  Card,
  Center,
  Group,
  Loader,
  SegmentedControl,
  SimpleGrid,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { BarChart } from '@mantine/charts'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { usd, usdCompact } from '../format'

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card withBorder padding="md">
      <Text size="xs" c="dimmed" tt="uppercase">
        {label}
      </Text>
      <Title order={3} mt={4}>
        {value}
      </Title>
      {hint && (
        <Text size="xs" c="dimmed">
          {hint}
        </Text>
      )}
    </Card>
  )
}

/**
 * Compensation analytics.
 *
 * Everything shown here is aggregated in SQL and normalised to USD, so figures
 * are comparable across countries. The chart plots percentiles rather than
 * averages: an average is skewed by a handful of senior salaries, while the
 * median and quartiles describe what people are actually paid.
 */
export function AnalyticsPanel() {
  const [dimension, setDimension] = useState('department')

  const overview = useQuery({ queryKey: ['analytics', 'overview'], queryFn: api.overview })
  const distribution = useQuery({
    queryKey: ['analytics', 'distribution', dimension],
    queryFn: () => api.distribution(dimension),
  })

  const chartData =
    distribution.data?.groups.map((group) => ({
      key: group.key,
      P25: group.p25_usd_minor / 100,
      Median: group.median_usd_minor / 100,
      P75: group.p75_usd_minor / 100,
    })) ?? []

  return (
    <>
      <SimpleGrid cols={{ base: 2, md: 4 }} mb="md">
        <Stat
          label="Employees"
          value={(overview.data?.employee_count ?? 0).toLocaleString()}
          hint="active, with a salary on record"
        />
        <Stat
          label="Annual payroll"
          value={usdCompact(overview.data?.total_payroll_usd_minor ?? 0)}
          hint="base salary, normalised to USD"
        />
        <Stat label="Median salary" value={usd(overview.data?.median_salary_usd_minor ?? 0)} />
        <Stat
          label="Countries"
          value={String(overview.data?.country_count ?? 0)}
          hint={`${overview.data?.currency_count ?? 0} currencies`}
        />
      </SimpleGrid>

      <Card withBorder mb="md" padding="md">
        <Group justify="space-between" mb="md">
          <Text fw={500}>Pay distribution</Text>
          <SegmentedControl
            size="xs"
            value={dimension}
            onChange={setDimension}
            data={[
              { value: 'department', label: 'Department' },
              { value: 'level', label: 'Level' },
              { value: 'country', label: 'Country' },
            ]}
          />
        </Group>

        {distribution.isLoading ? (
          <Center py="xl">
            <Loader size="sm" />
          </Center>
        ) : (
          <BarChart
            h={320}
            data={chartData}
            dataKey="key"
            valueFormatter={(value) => `$${value.toLocaleString()}`}
            series={[
              { name: 'P25', color: 'blue.3' },
              { name: 'Median', color: 'blue.6' },
              { name: 'P75', color: 'blue.9' },
            ]}
          />
        )}
      </Card>

      <Card withBorder p={0}>
        <Table.ScrollContainer minWidth={700}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{dimension === 'country' ? 'Country' : dimension}</Table.Th>
                <Table.Th ta="right">Headcount</Table.Th>
                <Table.Th ta="right">Annual payroll</Table.Th>
                <Table.Th ta="right">P25</Table.Th>
                <Table.Th ta="right">Median</Table.Th>
                <Table.Th ta="right">P75</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {distribution.data?.groups.map((group) => (
                <Table.Tr key={group.key}>
                  <Table.Td>{group.key}</Table.Td>
                  <Table.Td ta="right">{group.headcount.toLocaleString()}</Table.Td>
                  <Table.Td ta="right">{usdCompact(group.total_usd_minor)}</Table.Td>
                  <Table.Td ta="right">{usd(group.p25_usd_minor)}</Table.Td>
                  <Table.Td ta="right">{usd(group.median_usd_minor)}</Table.Td>
                  <Table.Td ta="right">{usd(group.p75_usd_minor)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Card>
    </>
  )
}
