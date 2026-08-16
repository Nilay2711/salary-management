import { Container, Group, Tabs, Text, Title } from '@mantine/core'

import { EmployeeDirectory } from './components/EmployeeDirectory'
import { AnalyticsPanel } from './components/AnalyticsPanel'
import { OutliersPanel } from './components/OutliersPanel'

/**
 * Application shell.
 *
 * Three screens as tabs rather than routes. Employee detail opens in a drawer
 * over the directory, which matches how the work actually goes: scan the list,
 * open someone, close, keep scanning. A router would add a dependency and a
 * navigation model to gain deep links, which nobody has asked for.
 */
export default function App() {
  return (
    <Container size="xl" py="lg">
      <Group justify="space-between" align="flex-end" mb="lg">
        <div>
          <Title order={2}>Salary Management</Title>
          <Text c="dimmed" size="sm">
            ACME · compensation across 10 countries
          </Text>
        </div>
      </Group>

      <Tabs defaultValue="directory" keepMounted={false}>
        <Tabs.List mb="md">
          <Tabs.Tab value="directory">Employees</Tabs.Tab>
          <Tabs.Tab value="analytics">Analytics</Tabs.Tab>
          <Tabs.Tab value="outliers">Pay bands</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="directory">
          <EmployeeDirectory />
        </Tabs.Panel>
        <Tabs.Panel value="analytics">
          <AnalyticsPanel />
        </Tabs.Panel>
        <Tabs.Panel value="outliers">
          <OutliersPanel />
        </Tabs.Panel>
      </Tabs>
    </Container>
  )
}
