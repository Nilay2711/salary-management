import { Alert, Badge, Card, Center, Loader, Table, Text } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { usd } from '../format'

/**
 * Employees paid outside the P10-P90 band for their department and level.
 *
 * This is the retention question: someone well below their band is a
 * resignation waiting to happen, and someone well above is a budget question.
 * Rows are ordered by distance from the band, so the cases worth acting on
 * come first.
 */
export function OutliersPanel() {
  const outliers = useQuery({
    queryKey: ['analytics', 'outliers'],
    queryFn: () => api.outliers(50),
  })

  return (
    <>
      <Alert variant="light" mb="md">
        <Text size="sm">
          Employees paid outside the 10th–90th percentile band for their department and level,
          compared in USD. Groups with fewer than five people are skipped, because a percentile
          band over a handful of employees describes nothing.
        </Text>
      </Alert>

      <Card withBorder p={0}>
        <Table.ScrollContainer minWidth={900}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Code</Table.Th>
                <Table.Th>Name</Table.Th>
                <Table.Th>Department</Table.Th>
                <Table.Th>Level</Table.Th>
                <Table.Th ta="right">Salary (USD)</Table.Th>
                <Table.Th ta="right">Band</Table.Th>
                <Table.Th ta="right">Outside by</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {outliers.data?.items.map((item) => (
                <Table.Tr key={item.employee_code}>
                  <Table.Td>
                    <Text size="sm" ff="monospace">
                      {item.employee_code}
                    </Text>
                  </Table.Td>
                  <Table.Td>{item.full_name}</Table.Td>
                  <Table.Td>{item.department}</Table.Td>
                  <Table.Td>
                    <Badge variant="light" size="sm">
                      {item.level}
                    </Badge>
                  </Table.Td>
                  <Table.Td ta="right">{usd(item.usd_amount_minor)}</Table.Td>
                  <Table.Td ta="right">
                    <Text size="sm" c="dimmed">
                      {usd(item.band_low_usd_minor)} – {usd(item.band_high_usd_minor)}
                    </Text>
                  </Table.Td>
                  <Table.Td ta="right">{usd(item.deviation_usd_minor)}</Table.Td>
                  <Table.Td>
                    <Badge
                      size="sm"
                      variant="light"
                      color={item.position === 'below' ? 'orange' : 'grape'}
                    >
                      {item.position} band
                    </Badge>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>

        {outliers.isLoading && (
          <Center py="xl">
            <Loader size="sm" />
          </Center>
        )}

        {outliers.data?.items.length === 0 && (
          <Center py="xl">
            <Text c="dimmed" size="sm">
              Nobody is paid outside their band.
            </Text>
          </Center>
        )}
      </Card>
    </>
  )
}
